"""比赛开始提醒 — 订阅式定时推送。

提醒状态持久化在核心 Subscribe 表（经 gs_subscribe 读写），
推送统一走 Subscribe.send()，不直接遍历 gss.active_bot 硬推。
"""

import json
from datetime import datetime, timedelta, timezone
from typing import TypedDict

from gsuid_core.aps import scheduler
from gsuid_core.logger import logger
from gsuid_core.models import Event
from gsuid_core.server import on_core_start
from gsuid_core.subscribe import gs_subscribe
from gsuid_core.utils.database.models import Subscribe

TASK_NAME = "CS2UID比赛提醒"
_SUBSCRIBE_TYPE = "single"
_TZ_CN = timezone(timedelta(hours=8))
_JOB_PREFIX = "cs_remind_"

# 推送失败时的重试上限与间隔, 避免 bot 离线时提醒被永久丢弃。
_MAX_PUSH_RETRY = 3
_RETRY_INTERVAL = timedelta(minutes=5)
_push_retry: dict[str, int] = {}


class ReminderPayload(TypedDict):
    """订阅行 extra_data 里保存的提醒元信息。"""

    match_id: int
    match_time: int
    team1: str
    team2: str
    user_type: str


def _job_id(match_id: int, user_id: str, bot_id: str) -> str:
    """job id 必须带 bot_id, 否则同一用户在不同 bot 上的提醒会互相顶掉。"""
    return f"{_JOB_PREFIX}{match_id}_{bot_id}_{user_id}"


def _notify_at(match_time: int) -> datetime:
    """提醒时间 = 比赛开始前 10 分钟。"""
    return datetime.fromtimestamp(match_time / 1000, tz=_TZ_CN) - timedelta(
        minutes=10
    )


def _notice_text(team1: str, team2: str, match_id: int) -> str:
    return f"⏰ 比赛即将开始！\n{team1} vs {team2}\n比赛ID: {match_id}"


async def _drop_row(row: Subscribe) -> int:
    """只删这一行订阅。

    框架 delete_subscribe(single) 只按 user_id+task_name+uid 过滤, 不带 bot_id,
    直接用会把别的 bot 上的同名订阅一起删掉。
    """
    return await Subscribe.delete_row(id=row.id)


def _parse_payload(raw: str) -> ReminderPayload | None:
    """校验并解析订阅行里的提醒元信息。"""
    if not raw:
        return None
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        logger.warning("[CS2][提醒] 提醒元信息解析失败，已跳过")
        return None
    if not isinstance(data, dict):
        return None
    match_id = data.get("match_id")
    match_time = data.get("match_time")
    team1 = data.get("team1")
    team2 = data.get("team2")
    user_type = data.get("user_type")
    if not isinstance(match_id, int) or not isinstance(match_time, int):
        return None
    if not isinstance(team1, str) or not isinstance(team2, str):
        return None
    if not isinstance(user_type, str):
        return None
    return {
        "match_id": match_id,
        "match_time": match_time,
        "team1": team1,
        "team2": team2,
        "user_type": user_type,
    }


def _schedule_job(
    match_id: int,
    user_id: str,
    bot_id: str,
    user_type: str,
    notify_at: datetime,
) -> None:
    scheduler.add_job(
        func=_send_reminder,
        trigger="date",
        run_date=notify_at,
        id=_job_id(match_id, user_id, bot_id),
        name=f"CS2比赛{match_id}提醒",
        replace_existing=True,
        args=[match_id, user_id, bot_id, user_type],
    )


async def add_reminder(
    ev: Event,
    match_id: int,
    team1: str,
    team2: str,
    match_time: int,
) -> str:
    """添加比赛开始提醒（match_time 为毫秒时间戳）。"""
    notify_at = _notify_at(match_time)
    if notify_at <= datetime.now(_TZ_CN):
        return "比赛已开始或即将开始，无法设置提醒"

    exist = await gs_subscribe.get_subscribe(
        TASK_NAME,
        user_id=ev.user_id,
        bot_id=ev.bot_id,
        user_type=ev.user_type,
        uid=str(match_id),
    )
    if exist:
        return "已设置过该比赛的提醒"

    payload: ReminderPayload = {
        "match_id": match_id,
        "match_time": match_time,
        "team1": team1,
        "team2": team2,
        "user_type": ev.user_type,
    }
    await gs_subscribe.add_subscribe(
        _SUBSCRIBE_TYPE,
        TASK_NAME,
        ev,
        extra_message=_notice_text(team1, team2, match_id),
        uid=str(match_id),
        extra_data=json.dumps(payload, ensure_ascii=False),
    )
    _schedule_job(match_id, ev.user_id, ev.bot_id, ev.user_type, notify_at)

    match_dt = datetime.fromtimestamp(match_time / 1000, tz=_TZ_CN)
    logger.info(
        f"[CS2][提醒] 已添加提醒: {team1} vs {team2} (uid={ev.user_id[:4]}***)"
    )
    return (
        f"已设置提醒，将在 {match_dt.strftime('%m-%d %H:%M')} "
        "比赛开始前10分钟通知您"
    )


async def remove_reminder(ev: Event, match_id: int) -> str:
    """取消比赛开始提醒。"""
    rows = await gs_subscribe.get_subscribe(
        TASK_NAME,
        user_id=ev.user_id,
        bot_id=ev.bot_id,
        user_type=ev.user_type,
        uid=str(match_id),
    )
    if not rows:
        return "未找到该比赛的提醒"

    # 逐行删, 避免连带删掉别的 bot 上的同名订阅
    for row in rows:
        await _drop_row(row)
    jid = _job_id(match_id, ev.user_id, ev.bot_id)
    _push_retry.pop(jid, None)
    if scheduler.get_job(jid) is not None:
        scheduler.remove_job(jid)
    return "已取消该比赛的提醒"


async def _send_reminder(
    match_id: int,
    user_id: str,
    bot_id: str,
    user_type: str,
) -> None:
    """APScheduler job 回调：推送成功才清理订阅，失败保留并重试。"""
    rows = await gs_subscribe.get_subscribe(
        TASK_NAME,
        user_id=user_id,
        bot_id=bot_id,
        user_type=user_type,
        uid=str(match_id),
    )
    if not rows:
        return

    jid = _job_id(match_id, user_id, bot_id)
    for row in rows:
        try:
            code = await row.send(row.extra_message, force_direct=True)
        except (KeyError, ValueError) as e:
            # bot 在解析与发送之间掉线: 保留订阅, 下次再推
            logger.warning(f"[CS2][提醒] 推送异常 match={match_id} err={e}")
            code = -1
        if code == 0:
            logger.info(f"[CS2][提醒] 已推送比赛开始提醒 match={match_id}")
            _push_retry.pop(jid, None)
            await _drop_row(row)
            continue

        retry = _push_retry.get(jid, 0) + 1
        if retry > _MAX_PUSH_RETRY:
            logger.error(
                f"[CS2][提醒] 推送连续失败 {retry - 1} 次, 放弃该提醒 "
                f"match={match_id}"
            )
            _push_retry.pop(jid, None)
            await _drop_row(row)
            continue
        _push_retry[jid] = retry
        logger.warning(
            f"[CS2][提醒] 推送未送达, 将在 {_RETRY_INTERVAL} 后重试 "
            f"match={match_id} code={code}"
        )
        _schedule_job(
            match_id,
            user_id,
            bot_id,
            user_type,
            datetime.now(_TZ_CN) + _RETRY_INTERVAL,
        )


@on_core_start
async def reschedule_pending() -> None:
    """启动后重新注册所有未触发的提醒。"""
    now = datetime.now(_TZ_CN)
    rows = await gs_subscribe.get_subscribe(TASK_NAME)
    if not rows:
        return

    count = 0
    for row in rows:
        payload = _parse_payload(row.extra_data or "")
        if payload is None:
            continue
        match_dt = datetime.fromtimestamp(
            payload["match_time"] / 1000, tz=_TZ_CN
        )
        if match_dt <= now:
            await _drop_row(row)
            continue
        notify_at = _notify_at(payload["match_time"])
        if notify_at <= now:
            # 上次推送失败(重启前)但比赛还没开始, 补一次推送。
            notify_at = now + _RETRY_INTERVAL
        _schedule_job(
            payload["match_id"],
            row.user_id,
            row.bot_id,
            payload["user_type"],
            notify_at,
        )
        count += 1
    if count:
        logger.info(f"[CS2][提醒] 已重新注册 {count} 个待推送的比赛提醒")
