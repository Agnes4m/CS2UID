from __future__ import annotations

from typing import NotRequired, TypeAlias, TypedDict

JsonValue: TypeAlias = (
    str
    | int
    | float
    | bool
    | None
    | list["JsonValue"]
    | dict[str, "JsonValue"]
)
"""上游返回的结构未知的 JSON 值"""


class UsrInfo(TypedDict):
    """个人信息"""

    uid: str
    steamAccountId: int
    zqId: str
    nickname: str
    """名字"""
    avatar: str
    """头像url"""
    lastLoginTime: str
    """最后登录时间"""
    identity: int
    last_game_time: str
    is_green: int
    pwLevel: int
    """完美平台等级"""
    pre_rank: bool
    score: int
    grade: int
    ladderGrade: str
    """魔王C+"""


class UserInfo(TypedDict):
    code: int
    msg: str
    data: UsrInfo


class SeasonScore(TypedDict):
    score: int
    curr_s_stars: int
    match_count: int
    user_id: int
    season: str
    curr_s_level: int


class UserSeasonScore(TypedDict):
    code: int
    msg: str
    data: list[SeasonScore]


class UserDetailMap(TypedDict):
    map: str
    """地图英文名称"""
    mapImage: str
    """地图图片url"""
    mapLogo: str
    """地图logo url"""
    mapName: str
    """地图中文名称"""
    totalMatch: int
    """该地图总场次"""
    winCount: int
    """该地图胜场"""
    totalKill: int
    """该地图总击杀"""
    totalAdr: float
    """累计adr"""
    rank: None
    """排名(大概)"""
    ratingSum: float
    """评分"""
    rwsSum: float
    """胜方RWS"""
    deathNum: int
    """该地图总死亡"""
    firstKillNum: int
    """该地图首杀数"""
    firstDeathNum: int
    """该地图首死数"""
    headshotKillNum: int
    """该地图爆头数"""
    matchMvpNum: int
    """该地图MVP数"""
    threeKillNum: int
    """该地图三杀数"""
    fourKillNum: int
    """该地图四杀数"""
    fiveKillNum: int
    """该地图五杀数"""
    v3Num: int
    """该地图1V3数"""
    v4Num: int
    """该地图1V4数"""
    v5Num: int
    """该地图1V5数"""
    scuffle: bool
    """是否是混战模式"""


class UserDetailhotWeapons(TypedDict):
    """主要武器数据"""

    weaponImage: str
    """武器图片url"""
    weaponName: str
    """武器名称"""
    weaponKill: int
    """武器击杀数"""
    weaponHeadShot: int
    """武器爆头数"""
    totalMatch: int


class UserDetailscoreList(TypedDict):
    """比赛记录"""

    matchId: str
    """比赛id"""
    score: int
    """赛后段位评分"""
    time: float
    """比赛时间戳"""
    stars: int
    slevel: int


class UserDetailhotWeapons2(TypedDict):
    name: str
    """武器英文名称"""
    image: str
    """武器图片url"""
    nameZh: str
    """武器中文名称"""
    matchNum: int
    """使用场次"""
    headshotSum: int
    """爆头数"""
    headshotRate: float
    """爆头率"""
    killNum: int
    """击杀数"""
    damageSum: int
    """伤害量"""
    avgDamage: float
    """平均伤害量"""
    firstShotHitCount: int
    """首发命中数"""
    firstShotShotCount: int
    """首发射击数"""
    firstShotAccuracy: float
    """首发命中率"""
    timeToKillCount: int
    """击杀时间"""
    timeToKillTotal: int
    """击杀总时间"""
    avgTimeToKill: int
    """平均击杀时间"""
    levelAvgTimeToKill: str
    """平均击杀时间评分"""
    levelAccuracy: str
    """命中率评分"""
    accuracyType: int
    """命中率类型"""
    levelAvgDamage: str
    """平均伤害评分"""
    levelHeadshotRate: str
    """爆头率评分"""
    levelAvgKillNum: str
    """平均击杀数评分"""
    sprayAccuracy: float
    """扫射精准度"""


class UserDetailData(TypedDict):
    steamId: str
    """64位steamid"""
    seasonId: str
    """赛季S16"""
    pvpRank: int
    avatar: str
    """头像url"""
    name: str
    """名字"""
    cnt: int
    """赛季场次"""
    kd: float
    """K/D"""
    winRate: float
    """胜率"""
    rating: float
    pwRating: float
    """完美平台Rating Pro"""
    hitRate: float
    commonRating: float
    kills: int
    """击杀数"""
    deaths: int
    """死亡数"""
    assists: int
    """助攻数"""
    mvpCount: int
    """MVP数"""
    gameScore: int
    rws: float
    """RWS胜利贡献"""
    adr: float
    """ADR平均回合伤害"""
    headShotRatio: float
    """爆头率"""
    entryKillRatio: float
    """首杀率"""
    k2: int
    """回合2杀数量"""
    k3: int
    """回合3杀数量"""
    k4: int
    """回合4杀数量"""
    k5: int
    """回合5杀数量"""
    multiKill: int
    """连杀数量"""
    vs1: int
    """残局1v1数量"""
    vs2: int
    """残局1v2数量"""
    vs3: int
    """残局1v3数量"""
    vs4: int
    """残局1v4数量"""
    vs5: int
    """残局1v5数量"""
    endingWin: int
    """残局胜利数量"""
    hotMaps: list[UserDetailMap]
    """常用地图战绩"""
    historyRatings: list[float]
    historyPwRatings: list[float]
    historyScores: list[int]
    historyRws: list[float]
    historyDates: list[str]
    """"2024-06-14 21:21:49"""
    titles: list[JsonValue]
    shot: float
    victory: float
    breach: float
    snipe: float
    prop: float
    vs1WinRate: float
    """1v1胜率"""
    summary: str
    """评价文字"""
    hotWeapons: list[UserDetailhotWeapons]
    avgWe: float
    """WE 制胜评价"""
    pvpScore: int
    """天梯段位分"""
    stars: int
    """星级"""
    scoreList: list[UserDetailscoreList]
    weList: list[float]
    """we评分变化"""
    hotWeapons2: list[UserDetailhotWeapons2]
    """武器数据2"""


class UserDetailRequest(TypedDict):
    """detail返回数据"""

    statusCode: str
    errorMessage: str
    data: UserDetailData


class TagDecoration(TypedDict):
    """
    [
    {
    "name": "装备",
    "category": "Type",
    "internal_name": "CSGO_Type_Equipment",
    "category_name": "类型"
    },
    {
    "name": "宙斯 X27 电击枪",
    "category": "Weapon",
    "internal_name": "weapon_taser",
    "category_name": "武器"
    },
    {
    "name": "千瓦收藏品",
    "category": "ItemSet",
    "internal_name": "set_community_33",
    "category_name": "收藏品"
    },
    {
    "name": "StatTrak™",
    "category": "Quality",
    "internal_name": "strange",
    "category_name": "类别"
    },
    {
    "name": "保密",
    "category": "Rarity",
    "internal_name": "Rarity_Legendary_Weapon",
    "category_name": "品质"
    },
    {
    "name": "略有磨损",
    "category": "Exterior",
    "internal_name": "WearCategory1",
    "category_name": "外观"
    }
    ],
    """

    name: str
    """中文名"""
    category: str
    """英文名"""
    internal_name: str
    """英文属性"""
    category_name: str
    """中文属性"""


class OneGet(TypedDict):
    itemId: int
    """物品id"""
    goodsId: int
    """物品种类id"""
    name: str
    """物品名称"""
    marketName: str
    """物品市场名称"""
    picUrl: str
    """图片url"""
    steamPrice: int
    """物品steam价格100倍"""
    suggestPrice: int
    """物品buff价格100倍"""
    description: str
    """物品描述"""
    decorationTags: list[TagDecoration]


class SteamGet(TypedDict):
    totalCount: int
    """物品数量"""
    totalPrice: int
    """总物品steam价格100倍"""
    previewItem: list[OneGet]


class SteamGetRequest(TypedDict):
    """steamcn库存返回数据"""

    code: int
    message: str
    result: SteamGet


class UserhomeMap(TypedDict):
    map: str
    """地图英文名"""
    mapImage: str
    """地图url"""
    mapLogo: str
    """地图logo url"""
    mapName: str
    """地图中文名"""
    totalMatch: int
    """场次"""
    winCount: int
    """胜场"""
    totalKill: int
    """击杀"""
    totalAdr: float
    """adr总和"""
    rank: int
    """等级，0为无段位"""
    ratingSum: float
    """ration总和"""
    rwsSum: float
    """rws总和"""
    deathNum: int
    """死亡"""
    firstKillNum: int
    """首杀"""
    firstDeathNum: int
    """首死"""
    headshotKillNum: int
    """爆头"""
    matchMvpNum: int
    """mvp次数"""
    threeKillNum: int
    """三杀数"""
    fourKillNum: int
    """四杀数"""
    fiveKillNum: int
    """五杀数"""
    v3Num: int
    """1v3残局"""
    v4Num: int
    """1v4残局"""
    v5Num: int
    """1v5残局"""


class UserhomeWeapon(TypedDict):
    weaponImage: str
    """图片url"""
    weaponName: str
    """名称"""
    weaponKill: int
    """击杀"""
    weaponHeadShot: int
    """爆头"""
    totalMatch: int
    """击杀场次"""


class UserHomedetailData(TypedDict):
    steamId: str
    historyWinCount: int
    """胜场"""
    cnt: int
    """总场次"""
    kd: float
    """kd"""
    winRate: float
    """胜方Rate"""
    rating: float
    kills: int
    """击杀数"""
    deaths: int
    """死亡数"""
    assists: int
    """助攻数"""
    rws: float
    adr: float
    kast: int
    endingWin: int
    """残局胜场"""
    k3: int
    """回合3杀"""
    k4: int
    """回合4杀"""
    k5: int
    """回合5杀"""
    vs3: int
    vs4: int
    vs5: int
    multiKill: int
    headShotRatio: float
    """爆头率"""
    entryKillRatio: float
    """首杀率"""
    awpKillRatio: float
    """狙首杀率"""
    flashSuccessRatio: float
    """闪白率"""
    hotMaps: list[UserhomeMap]
    hotWeapons: list[UserhomeWeapon]
    historyRatings: list[float]
    historyRanks: list[int]
    historyComprehensiveScores: list[float]
    historyRws: list[float]
    historyDates: list[str]
    """2024-06-13 21:10:39"""
    refreshed: bool
    entryKillAvg: float
    matchList: list[Match]
    nickName: str
    """姓名"""
    avatar: str
    """头像url"""
    friendCode: str
    """好友码"""
    hours: int
    """游戏时间"""
    rank: int
    """- 1-6 白银 Silver
    - 7-10 黄金 Gold Nova
    - 11 ak Master Guardian I
    - 12 麦穗ak  Master Guardian II
    - 13 双ak Master Guardian Elite
    - 14 菊花 Distinguished Master Guardian
    - 15 老鹰 Legendary Eagle
    - 16 大老鹰 Legendary Eagle Master
    - 17 小地球 Supreme Master First Class
    - 18 大地球 The Global Elite"""
    authStats: int


class UserHomedetailRequest(TypedDict):
    statusCode: int
    errorMessage: str
    data: UserHomedetailData


class UserFall(TypedDict):
    """官匹箱子刷新"""

    curLevel: int
    """当前等级"""
    levelUpProgress: int
    """当前经验百分比"""
    refreshTimePoint: int
    """刷新时间"""
    statusDesc: str
    """掉落说明中文"""
    levelTitle: str
    """军衔中文"""
    levelIcon: str
    """图片url"""


class UserFallRequest(TypedDict):
    code: int
    message: str
    result: UserFall


class Match(TypedDict):
    matchId: str
    """完美匹配id"""
    playerId: str
    """玩家id"""
    honor: str | None
    k4: int
    k5: int
    matchScore: int
    mapUrl: str
    mapLogo: str
    mapName: str
    """地图中文名"""
    steamName: str | None
    steamAvatar: str | None
    team: int
    winTeam: int
    score1: int
    score2: int
    rating: float
    pwRating: float
    startTime: str
    """2024-06-13 21:10:39"""
    endTime: str
    timeStamp: int
    pageTimeStamp: int
    kill: int
    death: int
    assist: int
    duration: int
    """游戏分钟"""
    dataSource: int
    """3是完美平台，1是国服官匹"""
    mode: str
    """天梯普通对局"""
    pvpMvp: bool
    """是否是MVP"""
    greenMatch: bool
    pvpScore: int
    """匹配结束分数"""
    pvpScoreChange: int
    """分数变化"""
    pvpScoreChangeType: int
    """未知，0"""
    pvpStars: int
    """星级"""
    group: bool
    """是否组队"""
    rank: int
    oldrank: int
    pvpGrading: int
    we: float
    """we评分"""
    status: int


class UserMatch(TypedDict):
    dataPublic: bool
    matchList: list[Match]


class UserMatchRequest(TypedDict):
    statusCode: int
    errorMessage: str
    data: UserMatch


class UserSearch(TypedDict):
    steamId: str
    """64位steamid"""
    pvpNickName: str
    """完美名称"""
    pvpAvatar: str
    """头像"""
    steamNickName: str
    """null"""
    steamAvatar: str
    """null"""
    appNickName: str
    """手机端名称"""
    userId: int
    ladderType: int


class UserSearchRequest(TypedDict):
    code: int
    message: str
    result: list[UserSearch]


class MatchTitelSats(TypedDict):
    statsDesc: str
    """统计描述"""
    dataDesc: str
    """数据描述"""
    type: int
    """描述类型
    1:好兄弟
    2:铁哥们
    11:输出机器
    """


class MatchTitel(TypedDict):
    steamid: str
    """MVP的steamid"""
    greenType: int
    """是否是绿色"""
    nickName: str
    """MVP的昵称"""
    avatar: str
    """MVP的头像"""
    kill: int
    """击杀数"""
    death: int
    """死亡数"""
    weSeason: bool
    """是否是天梯"""
    isVip: bool
    """是否是vip"""
    avatarFrame: str
    """头像框，空是null"""
    rating: float
    """评分"""
    pwRating: float
    """完美平台评分"""
    adpr: float
    """平均伤害"""
    rws: float
    """RWS"""
    we: float
    """WE评分"""
    pvpScore: int
    """对局分段"""
    map: str
    """地图名称"""
    mapZh: str
    """地图中文名称"""
    mapUrl: str
    """地图url"""
    mapLogo: str
    """地图logo url"""
    startTime: str
    """开始时间"""
    endTime: str
    """结束时间"""
    duration: int
    """游戏时间,单位分钟"""
    mode: str
    """模式：天梯普通对局"""
    gameMode: int
    """1"""
    mvpCnt: int
    """mvp数量"""
    statsDesc: str
    """统计描述"""
    dataDesc: str
    """数据描述"""
    type: int
    """描述类型"""


class MatchPlayer(TypedDict):
    playerId: str
    """玩家id"""
    highlightsData: str
    """未知，我的数据是null"""
    nickName: str
    """玩家昵称"""
    avatar: str
    """玩家头像"""
    vac: bool
    """是否被vac封禁"""
    team: int
    """队伍,1或者2"""
    kill: int
    """击杀数"""
    botKill: int
    """机器人击杀数"""
    negKill: int
    """击杀数"""
    entryKill: int
    """首杀数"""
    death: int
    """死亡数"""
    entryDeath: int
    """首死数"""
    assist: int
    """助攻数"""
    headShot: int
    """爆头数"""
    headShotRatio: float
    """爆头率"""
    rating: float
    """评分"""
    pwRating: float
    """完美平台评分"""
    damage: int
    itemThrow: int
    flash: int
    flashTeammate: int
    """闪白队友数"""
    flashSuccess: int
    """闪白数"""
    endGame: int
    mvpValue: int
    """mvp回合数"""
    score: int
    userForbidDTO: str
    """null"""
    banType: int
    """未知，我的数据是0"""
    twoKill: int
    """回合2杀数量"""
    threeKill: int
    """回合3杀数量"""
    fourKill: int
    """回合4杀数量"""
    fiveKill: int
    """回合5杀数量"""
    multiKills: int
    """残局连杀数量"""
    vs1: int
    """残局1v1数量"""
    vs2: int
    """残局1v2数量"""
    vs3: int
    """残局1v3数量"""
    vs4: int
    """残局1v4数量"""
    vs5: int
    """残局1v5数量"""
    headShotCount: int
    """爆头数"""
    dmgArmor: int
    """甲伤"""
    dmgHealth: int
    """血伤"""
    adpr: int
    """平均回合伤害"""
    fireCount: int
    """可能是火伤"""
    hitCount: int
    """可能射击命中次数"""
    rws: float
    """RWS胜利贡献"""
    pvpTeam: int
    """完美平台队伍id"""
    honor: str
    """未知，我的数据是1,4,2"""
    pvpScore: int
    """完美平台段位分"""
    pvpScoreChange: int
    """完美平台段位分变化"""
    matchScore: float
    """0.0"""
    we: float
    """we评分"""
    weapons: str
    """null"""
    throwsCnt: int
    """投掷数"""
    isVip: bool
    """是否是vip"""
    avatarFrame: str
    """头像框，空是null"""
    teamId: int
    """队伍id"""
    pvpNormalRank: str
    snipeNum: int
    """狙杀数"""
    firstDeath: int
    """首死数"""
    mvp: bool
    """是否是mvp"""


class MatchDetail(TypedDict):
    matchId: str
    """完美匹配id"""
    map: str
    """地图名称"""
    mapEn: str
    """地图英文名称"""
    mapUrl: str
    """地图url"""
    matchType: str
    """不知道是啥，反正我这是null"""
    mapLogo: str
    """地图logo url"""
    startTime: str
    """开始时间"""
    endTime: str
    """结束时间"""
    duration: int
    """游戏时间,单位分钟"""
    winTeam: int
    """胜利队伍"""
    score1: int
    """胜利队伍1回合"""
    score2: int
    """胜利队伍2回合"""
    halfScore1: int
    """半场队伍1胜利回合"""
    halfScore2: int
    """半场队伍2胜利回合"""
    extraScore1: int
    """加时赛队伍1胜利回合"""
    extraScore2: int
    """加时赛队伍2胜利回合"""
    team1PvpId: int
    """队伍1完美平台id"""
    team2PvpId: int
    """队伍2完美平台id"""
    pvpLadder: bool
    """是否是完美平台天梯"""
    halfCamp1: int
    """未知，我的数据是3"""
    greenMatch: bool
    """是否是绿色对局"""


class MatchTotal(TypedDict):
    base: MatchDetail
    players: list[MatchPlayer]


class MatchAdvance(TypedDict):
    """其他数据"""

    steamId: str
    """64位steamid"""
    hitRate: float
    """扫射率"""
    scramRate: float
    """急停率"""
    tradeRate: float
    """拉枪率"""
    tradeFragRate: float
    """补枪率"""


class EventTeamDTO(TypedDict):
    id: int
    teamId: int
    name: str
    vrsRank: int
    logoBlack: str
    logoWhite: str
    rank: int | None
    location: str | None
    talkId: int | None
    isSupportTeam: int
    dataMapStatistics: str | None
    playerDTOList: list[EventMatchPlayer] | None


class EventMapBPDTO(TypedDict):
    """单张地图的战队对阵信息"""

    mapId: int
    teamId: int
    teamLogo: str
    teamName: str
    mapName: str
    mapUrl: str
    type: int


class EventSingleMatchDataDTO(TypedDict):
    """单图比分数据"""

    homeTeamName: str
    homeTeamLogo: str
    homeTeamId: int
    awayTeamName: str
    awayTeamLogo: str
    awayTeamId: int
    homeWinIcon: str
    awayWinIcon: str
    boxNum: int
    mapId: int
    scores: str


class EventLiveRoomInfo(TypedDict):
    """直播房间信息"""

    roomId: str
    platform: int


class EventPerformancePlayer(TypedDict):
    """选手在本场的表现数据"""

    playerId: int
    name: str
    img: str
    scoreList: NotRequired[list[int]]
    firstKillsList: NotRequired[list[int]]
    awpKillsList: NotRequired[list[int]]


class EventPerformanceStats(TypedDict):
    """本场选手表现汇总"""

    matchId: int
    statsId: int
    team1List: list[EventPerformancePlayer]
    team2List: list[EventPerformancePlayer]


class EventCsgoEventDTO(TypedDict):
    id: int
    eventId: int
    name: str
    thumbnail: str
    logo: str
    startTime: int
    endTime: int
    prize: str
    regionDTO: EventCardRegion | None
    teamNumber: int | None
    publishType: int
    scheduledTime: int | None
    weight: int
    publishTime: int | None
    status: int
    teamDTOList: list[EventTeamDTO] | None
    type: int
    topic: int | None
    nameZh: str
    eventType: int
    hot: bool
    important: bool
    subImportant: bool
    background: str | None
    eventSubType: int
    liveType: int
    description: str | None
    level: str | None
    prizeList: list[JsonValue]


class EventMatchDTO(TypedDict):
    id: int
    matchId: int
    namiMatchId: int
    eventId: int
    startTime: int
    team1Id: int
    namiTeam1Id: int | None
    team1DTO: EventTeamDTO
    team2Id: int
    namiTeam2Id: int | None
    team2DTO: EventTeamDTO
    score1: int | None
    score2: int | None
    bo: str
    star: int
    winnerTeamId: int | None
    matchType: int
    status: int
    statsDTOList: list[EventMatchStats] | None
    csgoEventDTO: EventCsgoEventDTO
    matchDetailDTO: JsonValue | None
    mapBPDTOS: list[EventMapBPDTO] | None
    singleMatchDataDTOS: list[EventSingleMatchDataDTO] | None
    subscribeStatus: int | None
    roomId: str | None
    platform: int | None
    liveRoomInfo: dict[str, int]
    liveRoomInfoList: list[EventLiveRoomInfo]
    stageId: int | None
    stageName: str | None
    newsId: int
    matchIdList: list[int] | None
    completedStatus: int | None
    hasPredict: bool
    performanceStatsList: list[EventPerformanceStats] | None
    description: str | None
    endTime: int | None
    venue: JsonValue | None
    teamSupportRateMap: dict[str, int]


class EventMatchResponse(TypedDict):
    dtoList: list[EventMatchDTO]
    itemCount: int
    csgoEventDTO: EventCsgoEventDTO | None


class EventMatchResult(TypedDict):
    matchResponse: EventMatchResponse


class EventMatchListResponse(TypedDict):
    code: int
    message: str
    result: EventMatchResult


class EventCardRegion(TypedDict):
    id: int | None
    location: str | None
    locationCn: str | None
    image: str | None


class EventInfoDTO(TypedDict):
    """关联赛事的简要信息"""

    eventId: int
    name: str
    thumbnail: str
    logo: str


class EventCardDetailDTO(TypedDict):
    eventId: int
    name: str
    startTime: int
    region: EventCardRegion | None
    endTime: int
    prize: str
    thumbnail: str
    teamNumber: int
    level: str | None
    logo: str
    teamDTOList: list[EventTeamDTO]
    sourceEventInfoList: list[EventInfoDTO]
    targetEventInfoList: list[EventInfoDTO]


class EventMonthCardGroup(TypedDict):
    matchDate: str
    eventCardDetails: list[EventCardDetailDTO]


class EventCardDetailResponse(TypedDict):
    code: int
    message: str
    result: list[EventMonthCardGroup]


class VrsInviteSpotBreakdown(TypedDict):
    count: int
    label: str
    regionClass: str


class VrsInviteEvent(TypedDict):
    eventId: int
    eventHref: str
    valveRankingEventUrl: str
    name: str
    eventNameAlt: str
    invitesSummary: str
    inviteDateText: str
    spotBreakdown: list[VrsInviteSpotBreakdown]
    logoUrl: str | None


class EventVrsInvitesResponse(TypedDict):
    code: int
    message: str
    result: list[VrsInviteEvent]


class EventListItemDTO(TypedDict):
    id: int
    eventId: int
    name: str
    nameZh: str
    thumbnail: str
    logo: str
    startTime: int
    endTime: int
    prize: str
    regionDTO: EventCardRegion | None
    teamNumber: int | None
    teamDTOList: list[EventTeamDTO] | None
    type: int
    eventType: int
    hot: bool
    important: bool
    eventSubType: int
    description: str
    status: int
    background: str | None


class EventListResponseData(TypedDict):
    dtoList: list[EventListItemDTO]
    itemCount: int


class EventListResponseResult(TypedDict):
    eventResponse: EventListResponseData


class EventListResponse(TypedDict):
    code: int
    message: str
    result: EventListResponseResult


class EventMatchMapDTO(TypedDict):
    nameEn: str
    nameZh: str
    image: str


class EventMatchPlayer(TypedDict):
    id: int
    playerId: int
    steamId: str
    teamId: int
    name: str
    image: str
    country: str | None
    countryImage: str | None
    coach: bool


class EventMatchPlayerStats(TypedDict):
    kills: int
    deaths: int
    assists: int
    flashassists: int
    kast: float
    kddiff: int
    adr: float
    rating: float
    hskills: int
    openingKills: int
    openingDeaths: int
    playerDTO: EventMatchPlayer
    mkRating: float | None


class EventMatchStats(TypedDict):
    mapDTO: EventMatchMapDTO
    score1: int
    score2: int
    team1rating: float
    team2rating: float
    team1firstkills: int
    team2firstkills: int
    team1clutcheswon: int
    team2clutcheswon: int
    winnerTeamId: int
    team1PlayerStatsDTOList: list[EventMatchPlayerStats]
    team2PlayerStatsDTOList: list[EventMatchPlayerStats]
    team1PlayerStatsCSiceDTOList: list[EventMatchPlayerStats]
    team2PlayerStatsCSiceDTOList: list[EventMatchPlayerStats]
    team1PlayerStatsCTSiceDTOList: list[EventMatchPlayerStats]
    team2PlayerStatsCTSiceDTOList: list[EventMatchPlayerStats]


class EventMatchDetailItem(TypedDict):
    match: EventMatchDTO  # wraps match detail


class EventMatchDetailResponse(TypedDict):
    code: int
    message: str
    result: EventMatchDetailItem


class PlayerAnalysisStats(TypedDict):
    playerId: int
    name: str
    avatar: str
    kast: str
    kpr: float
    dpr: float
    adr: float
    impact: float | None
    rating: float


class TeamPlayerAnalysis(TypedDict):
    teamId: int
    playerStatsList: list[PlayerAnalysisStats]


class EventPlayerAnalysisResponse(TypedDict):
    code: int
    message: str
    result: list[TeamPlayerAnalysis]


class MatchShareData(TypedDict):
    namiId: int
    title: str
    summary: str
    imgUrl: str
    homeName: str
    awayName: str
    eventName: str
    score1: int | None
    score2: int | None


class MatchShareResponse(TypedDict):
    code: int
    message: str
    result: MatchShareData
