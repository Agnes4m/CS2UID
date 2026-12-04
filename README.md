<!-- markdownlint-disable MD033 -->
# CS2UID

<p align="center">
  <a href="https://github.com/Agnes4m/CS2UID"><img src="/ICON.png" width="256" height="256" alt="CS2lUID"></a>
</p>
<h1 align = "center">CS2UID 0.2.0</h1>
<h4 align = "center">🚧支持QQ群/频道、OneBot、微信、KOOK、Tg、飞书、DoDo、米游社、Discord的CS2 bot插件🚧</h4>
<div align = "center">
        <a href="http://docs.gsuid.gbots.work/#/" target="_blank">安装文档</a>
</div>

## 丨安装提醒

> **注意：该插件为[早柚核心(gsuid_core)](https://github.com/Genshin-bots/gsuid_core)的扩展，具体安装方式可参考[GenshinUID](https://github.com/KimigaiiWuyi/GenshinUID)**
>
> 支持NoneBot2 & HoshinoBot & ZeroBot & YunzaiBot & Koishi的CS2(原名CSGO)游戏Bot插件

## 注意

**现已将指令`csgo`改为`cs`**

可以使用**扫码登录**无需抓包

+ [常见问题](question.md)

## 丨安装方式

方法一：指令`core安装插件CS2UID`

<details><summary>方法二： 手动安装</summary><p>

```bash
cd gsuid_core
cd plugins

# 安装CS2UID
git clone https://github.com/Agnes4m/CS2UID.
# 返回主目录
cd ../

# 启动Bot（如此时GsCore正在运行，请先使用Ctrl+C快捷键关闭GsCore，无需重启Bot（如NoneBot2））
uv run core
```

</p></details>

## 丨功能 (全部指令见帮助指令内)

绑定切换删除UID - 命令:cs绑定UID、cs删除UID、cs切换UID、cs绑定UID5e、cs删除UID5e、cs切换UID5e

扫码登录 - 命令: cs扫码登录 / cs登录 (推荐使用，可自动获取token和绑定UID)

帮助 - 命令: cs帮助

<details><summary>查询基本信息 - 命令: cs查询</summary><p>
<a href="https://github.com/Agnes4m/CS2UID/blob/main/img/test1.jpg"><img src="./img/test1.png" width="360" height="800" alt="CS2lUID_查询"></a>
</p></details>

<details><summary>查询官匹基本信息 - 命令: cs查询官匹</summary><p>
<a href="https://github.com/Agnes4m/CS2UID/blob/main/img/test2.jpg"><img src="./img/test2.png" width="360" height="800" alt="CS2lUID_官匹"></a>
</p></details>

<details><summary>查询steam库存 - 命令: cs库存</summary><p>
<a href="https://github.com/Agnes4m/CS2UID/blob/main/img/test3.jpg"><img src="./img/test3.png" width="360" height="800" alt="CS2lUID_库存"></a>
</p></details>

查询好友码 - 命令: cs好友码

搜索用户 - 命令: cs搜索 + name

赛事服务:
- `cs赛事` / `cs比赛` — 热门赛事列表，支持子类型(major/blast/esl/iem/pgl...)
- `cs赛程` — 对局赛程，支持 今天/昨天/明天/日期

赛程提醒:
- `cs订阅赛程 <比赛ID>` — 订阅比赛开始前10分钟的私聊提醒（比赛ID见赛程列表）
- `cs取消订阅赛程 <比赛ID>` — 取消订阅
- 推送失败（机器人离线等）不会丢订阅，会每 5 分钟重试，最多 3 次

<details><summary>查询对局记录信息 - 命令: cs对局记录</summary><p>
<a href="https://github.com/Agnes4m/CS2UID/blob/main/img/test4.jpg"><img src="./img/test4.png" width="360" height="800" alt="CS2lUID_对局信息"></a>
</p></details>

<details><summary>查询地图道具点位 - 命令: cs道具（已过时)</summary><p>

+ 参数以空格间隔，参数数量为0-4
+ 如果参数为0，返回地图
+ 如果参数为1，地图存在返回地图开始点位
+ 如果参数为2，地图存在返回地图目的点位
+ 如果参数为3且最后一个参数是道具(火/烟/闪/雷),则默认开始点位和目的点位一致
+ 如果参数为4，则正常输出攻略

<a href="https://github.com/Agnes4m/CS2UID/blob/main/img/test5.jpg"><img src="./img/test5.png"  alt="CS2lUID_道具"></a>
</p></details>

### 管理员功能

+ 添加TK/uid（私聊） - 命令: cs添加tk|cs添加uid

+ 下载拓展资源 - 命令: cs下载全部资源（下载完成后会重建索引，`cs道具` 无需重启即可使用）

## 丨使用方式

> 涉及账号凭据的指令（`cs扫码登录`、`cs添加tk`、`cs添加sk`、`cs添加uid`）**只支持私聊**，在群聊里发送不会生效，也不会把你的凭据发到群里。
>
> 插件配置文件在 `data/CS2UID/config.json`，可改默认登录平台、赛事列表条数等。

### 完美抓包

1. 安装插件
2. 使用**小号**打开**完美对战平台**
3. 打开Fiddler或者其他抓包软件，抓取**pwasteamid**和**access_token**
   1. host为`pwaweblogin.wmpvp.com`的请求
   2. 部分Cookie中**steam_cn_token**的值是等同**access_token**的值的

4. 私聊Bot，发送`cs添加uid|tk` ，并在**命令后面直接**附上你第三步获取到的**pwasteamid**和**access_token**
   1. `cs添加uid 4000****4000`
   2. `cs添加tk 1e15****f5w8`
   3. 如果不添加则无法使用cs指令查询

5. 可以正常使用Bot了！
   1. 使用`cs搜索`查询自己的64位steamid，也可以通过steam或者完美平台个人信息自行查询
   2. 发送`cs绑定uid + name`
   3. 可以进行查询，使用`cs查询`进行查询即可

### 5e抓包(仅安卓)

1. 安装插件
2. 使用**小号**打开**5e对战平台app**
3. 打开小黄鸟或者其他抓包软件，抓取**token**
   1. host为`app.5eplay.com`或`ya-api-app.5eplay.com`的请求
   2. 基本能抓到的包都有这个参数

4. 私聊Bot，发送`cs添加sk` ，并在**命令后面直接**附上你第三步获取到的**token**
   1. `cs添加sk WOSFNJX****`
   2. 如果不添加则无法使用`cs搜索`指令查询

5. 可以正常使用Bot了！
   1. 使用`cs搜索5e`查询自己的5e uid
   2. 发送`cs绑定uid5e + name`
   3. 可以进行查询，使用`cs查询5e`进行查询即可

## 丨当前进度

+ [x] 查询完美基本信息
+ [ ] 查询官匹基本信息
+ [x] 查询steam饰品库存
+ [x] 查询好友码
+ [x] 查询完美平台对局记录
+ [x] 查询官匹对局记录
+ [x] 通过名称搜索用户
+ [ ] 查询今日赛事安排
+ [x] 统一core的帮助图片
+ [x] gs站资源图片下载
+ [x] 5e等其他平台战绩查询(目前遇到core架构问题读取不出来5e平台)

## 丨隐私与免责声明

+ 本插件调用的是完美世界（`wmpvp.com`）与 5E（`5eplay.com`）的**非公开接口**，官方随时可能变更，请自行评估可用性。
+ 你的 `access_token` / `pwasteamid` / 5E `token` 只会保存在你自己的机器人数据库（`cs2user` 表）里，用于代表你查询自己的战绩；插件不会把你的凭据发往其它域名。
+ 建议使用小号，并**定期清理凭据**；若完美 / 5E 判定你的账号异常，接口可能返回「登录失效」，此时重新扫码登录即可。
+ 插件作者不对因第三方接口变更或账号风控造成的数据异常负责。

## 丨其他

+ 本项目仅供学习使用，请勿用于商业用途
+ 喜欢可以点个star，欢迎大佬pr支持本项目
+ [个人讨论交流群](https://jq.qq.com/?_wv=1027&k=HdjoCcAe), 如果iss没回复可以群里找
+ 头像和图片来自完美平台CS虚拟主播[永恒娘](https://b23.tv/DKblgCH)，侵删
+ [GPL-3.0 License](https://github.com/qwerdvd/StarRailUID/blob/master/LICENSE)
