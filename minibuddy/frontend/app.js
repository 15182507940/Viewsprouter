/* MiniWorkBuddy 信息茧房检测 Agent 前端
 * 有后端时用 SSE 接真实主循环；纯前端打开时降级 MOCK。
 */
(function () {
  "use strict";

  const ONLINE = location.protocol.startsWith("http");
  const API = "";

  /* ================= MOCK 数据（降级用） ================= */
  // 注意：这里的 psych 必须跟后端 profile_psych 同格式（TYPE/FINDING/COST/MISMATCH/TURN），
  // 否则离线演示时茧型卡会渲染不出来，一堆字段名直接摊在页面上。
  const SAMPLES = {
    cocoon: {
      label: "茧房型样例", records: 180,
      userNote: "茧房型 · 娱乐游戏占 78% · 深夜过半",
      metrics: { entropy: 0.52, diversity: 0.30, repeat_rate: 0.83, night_ratio: 0.59, save_rate: 0.86 },
      category_dist: { "娱乐": 0.83, "游戏": 0.11, "科技": 0.07 },
      psych: "TYPE: 收藏当阅读型\n"
        + "FINDING: 你这 180 条里，有 52 条是同一类东西：「萌宠搞笑」，28 天里有 27 天出现，而且全部来自「猫狗双全」一个人。后面接着的是「综艺现场」50 条、「爆笑瞬间」47 条。比如《萌宠搞笑｜经典回放》。\n"
        + "COST: 你把「存下来」当成了「看过了」，收藏夹变成了待办清单。按这个结构，收藏了 154 条（占 86%），存下来的动作比看完多。\n"
        + "MISMATCH: 你说自己停不下来，数据是同一件事，只是更具体：22 点以后有 116 条，最狠的一段 8 条挤在 22:06 到 22:41 之间。\n"
        + "TURN: 打开收藏夹，从最早那条开始，只看一条；看完再决定它要不要留着。",
      evidence: {
        total: 180, days_span: 28, distinct_titles: 48, repeat_ratio: 0.733,
        topic_clusters: [
          { name: "萌宠搞笑", n: 52, share: 0.289, days: 27, author_n: 1, authors: ["猫狗双全"],
            titles: ["萌宠搞笑｜经典回放", "萌宠搞笑｜这波操作我服", "萌宠搞笑｜同事发来的"] },
          { name: "综艺现场", n: 50, share: 0.278, days: 26, author_n: 1, authors: ["综艺切片站"],
            titles: ["综艺现场｜笑到打鸣", "综艺现场｜宿舍名场面", "综艺现场｜我妈以为我在学习"] },
          { name: "爆笑瞬间", n: 47, share: 0.261, days: 23, author_n: 1, authors: ["沙雕图鉴"],
            titles: ["爆笑瞬间｜经典回放", "爆笑瞬间｜期末周的室友", "爆笑瞬间｜这波操作我服"] },
        ],
        hour_slots: [
          { slot: "上午 8–12 点", n: 14, cat: "娱乐", cat_n: 12 },
          { slot: "午间 12–14 点", n: 9, cat: "娱乐", cat_n: 7 },
          { slot: "下午 14–18 点", n: 21, cat: "娱乐", cat_n: 18 },
          { slot: "晚上 18–22 点", n: 20, cat: "娱乐", cat_n: 15 },
          { slot: "深夜 22–2 点", n: 116, cat: "娱乐", cat_n: 97 },
        ],
      },
      pool: [
        { label: "社会学", items: [
          { who: "学院派Academia", fans_text: "162 万", space: "https://space.bilibili.com/96639395", video: { title: "【硬核社会学】996、内卷、打工人：马克思为什么是对的（上）", url: "https://www.bilibili.com/video/BV18z4y1C7rX", duration: "46:37", play_text: "709 万", fav_rate: 0.0594 } },
          { who: "哈里大王", fans_text: "92.4 万", space: "https://space.bilibili.com/611092306", video: { title: "不合群？不想社交？社会学带你看清不合群的本质", url: "https://www.bilibili.com/video/BV1KPUZYTECq", duration: "25:51", play_text: "196 万", fav_rate: 0.0592 } },
        ] },
        { label: "生物与演化", items: [
          { who: "龙女之声", fans_text: "195 万", space: "https://space.bilibili.com/18706318", video: { title: "这个王者明明超强却喜欢捡垃圾吃【龙女动物学15】软甲纲", url: "https://www.bilibili.com/video/BV1hz411i7cD", duration: "17:20", play_text: "498 万", fav_rate: 0.0256 } },
          { who: "芳斯塔芙", fans_text: "499 万", space: "https://space.bilibili.com/72270557", video: { title: "【鬼谷闲谈】由癌细胞演化成的动物？", url: "https://www.bilibili.com/video/BV1Ze4y1t7Fe", duration: "14:12", play_text: "541 万", fav_rate: 0.0154 } },
        ] },
        { label: "物理与数学", items: [
          { who: "毕导", fans_text: "843 万", space: "https://space.bilibili.com/254463269", video: { title: "【毕导】在这个简单的问题上，你学的教材可能一直是错的", url: "https://www.bilibili.com/video/BV1ZJ9CY4EzR", duration: "12:39", play_text: "1217 万", fav_rate: 0.0261 } },
          { who: "尽整没用的", fans_text: "154 万", space: "https://space.bilibili.com/7428971", video: { title: "极致的物理学美感(序)", url: "https://www.bilibili.com/video/BV1HC4y1W7vX", duration: "9:35", play_text: "360 万", fav_rate: 0.0198 } },
        ] },
        { label: "数学与逻辑", items: [
          { who: "漫士沉思录", fans_text: "152 万", space: "https://space.bilibili.com/266765166", video: { title: "全网最全！清华博士带你深入解读火柴人和数学的决斗（上）", url: "https://www.bilibili.com/video/BV1ou411t7Ho", duration: "19:10", play_text: "479 万", fav_rate: 0.0391 } },
          { who: "两颗熟李子", fans_text: "12.1 万", space: "https://space.bilibili.com/594380494", video: { title: "这是你理解相对论的另一种方法", url: "https://www.bilibili.com/video/BV17P4y1V7BX", duration: "9:48", play_text: "483 万", fav_rate: 0.0548 } },
        ] },
        { label: "经济史", items: [
          { who: "大蜡烛", fans_text: "104 万", space: "https://space.bilibili.com/3743849", video: { title: "一年血赚1000亿，世界最强医药公司发家资本史", url: "https://www.bilibili.com/video/BV1L7411g75v", duration: "10:57", play_text: "265 万", fav_rate: 0.0202 } },
          { who: "十五喵金融", fans_text: "39.0 万", space: "https://space.bilibili.com/474849572", video: { title: "史上最昂贵实验：中国不复工，世界经济会崩吗？硬核数字告诉你", url: "https://www.bilibili.com/video/BV14E411n7eF", duration: "12:10", play_text: "193 万", fav_rate: 0.0117 } },
        ] },
      ],
      resources: [
        { who: "星球研究所", tag: "第一站 · 先看点好看的", step: 1, real: true, demo: true, platform: "B站",
          fans_text: "580 万", why: "你 180 条里「娱乐」占 83%，这一站不换你爱看的形式，只换内容",
          video: { title: "只有中国，才会在这种地方造桥 【新天工开物】", url: "https://www.bilibili.com/video/BV1fXnXzJETg",
                   duration: "10:07", play_text: "1019 万", fav_text: "24.3 万", fav_rate: 0.0238 } },
        { who: "大象放映室", tag: "第二站 · 把这件事讲透", step: 2, real: true, demo: true, platform: "B站",
          fans_text: "529 万", why: "同一件事，换个把它讲透的人；短片负责让你入迷，长片负责让你懂",
          video: { title: "1998年之后，中国洪水为什么再没造成特大伤亡？【大国之治·防洪指挥系统】", url: "https://www.bilibili.com/video/BV1rFKH65Ez3",
                   duration: "26:44", play_text: "105 万", fav_text: "2.1 万", fav_rate: 0.02 } },
        { who: "本子在隔壁", tag: "第三站 · 换一副眼镜", step: 3, real: true, demo: true, platform: "B站",
          fans_text: "137 万", why: "你的记录里没有「社会学」——这一站是全新的框架，不是换个题材继续看",
          video: { title: "他人的「凝视」，是怎么毁掉你的？硬核社会学带你找回自己的「主角感」！", url: "https://www.bilibili.com/video/BV1Dz421z7r2",
                   duration: "10:03", play_text: "710 万", fav_text: "25.9 万", fav_rate: 0.0365 } },
        { who: "毕导", tag: "第四站 · 再开一扇门", step: 4, real: true, demo: true, platform: "B站",
          fans_text: "843 万", why: "你的记录里没有「物理与数学」——这一站是全新的框架，不是换个题材继续看",
          video: { title: "【毕导】在这个简单的问题上，你学的教材可能一直是错的", url: "https://www.bilibili.com/video/BV1ZJ9CY4EzR",
                   duration: "12:39", play_text: "1217 万", fav_text: "31.8 万", fav_rate: 0.0261 } },
        { who: "酋知鱼", tag: "第五站 · 顺手多带一个", step: 5, real: true, demo: true, platform: "B站",
          fans_text: "38.9 万", why: "你的记录里没有「海洋与深海」——这一站是全新的框架，不是换个题材继续看",
          video: { title: "冰仅仅是比水重一点，会对生命和文明造成什么无法挽回的严重后果吗？", url: "https://www.bilibili.com/video/BV1gk9BYTE1x",
                   duration: "13:56", play_text: "135 万", fav_text: "1.7 万", fav_rate: 0.0122 } },
        { who: "温竣岩", tag: "工业与工程", step: 0, alt: true, real: true, demo: true, platform: "B站",
          fans_text: "201 万", why: "同一个方向里另一条",
          video: { title: "太空三峡、逐日工程、西安往事，六十年前的三线建设，如何造就今天的科技狂想", url: "https://www.bilibili.com/video/BV16U4y1z79F",
                   duration: "24:52", play_text: "105 万", fav_text: "1.8 万", fav_rate: 0.0173 } },
        { who: "江寒在此", tag: "社会学", step: 0, alt: true, real: true, demo: true, platform: "B站",
          fans_text: "117 万", why: "社会学另一条，收藏率 3.9%",
          video: { title: "为什么有的人看起来一般，却不缺对象？大格局脱单指南！", url: "https://www.bilibili.com/video/BV1uG4y1Q7QU",
                   duration: "14:47", play_text: "225 万", fav_text: "8.7 万", fav_rate: 0.0386 } },
        { who: "纳豆奶奶", tag: "社会学", step: 0, alt: true, real: true, demo: true, platform: "B站",
          fans_text: "489 万", why: "社会学另一条",
          video: { title: "为什么韩国女性集体“绝育”？砸2000亿催生失败背后的社会撕裂。。", url: "https://www.bilibili.com/video/BV1Q6dNYjE1A",
                   duration: "10:18", play_text: "1084 万", fav_text: "11.5 万", fav_rate: 0.0106 } },
        { who: "小王Albert", tag: "工业与工程·进深", step: 0, alt: true, real: true, demo: true, platform: "B站",
          fans_text: "537 万", why: "基建的另一种讲法",
          video: { title: "基建换时间，在高度一体化但极不公平的全球化里，中国做对了什么？", url: "https://www.bilibili.com/video/BV1jDBNBMEnC",
                   duration: "19:54", play_text: "278 万", fav_text: "1.9 万", fav_rate: 0.0067 } },
        { who: "极客队长GeekLead", tag: "工业与工程", step: 0, alt: true, real: true, demo: true, platform: "B站",
          fans_text: "68.5 万", why: "芯片方向的入口",
          video: { title: "中国芯片最大痛点：光刻机咋就这么难？硬核科普！", url: "https://www.bilibili.com/video/BV1Fz4y167By",
                   duration: "8:29", play_text: "205 万", fav_text: "1.4 万", fav_rate: 0.007 } },
      ],
      plan: [
        "关掉自动连播，22:30 一到就退出。你深夜占 59%，基本都是连播带出来的。",
        "娱乐区看 20 分钟就插一条科技或纪录。科技只占 7%，这是最空的一格。",
        "新建一个只放 5 条的收藏夹，看完一条才许加。你现在 155 条，看完的不到三成。",
        "想刷娱乐时从搜索进，别从首页点。推荐位已经把你 83% 的时间锁住了。",
      ],
      check: "一周后看深夜占比有没有从 59% 掉到 45% 以下；没掉就是前两条没真做。",
      method: [
        "看完能一句话说出你原来不知道的东西吗？说不出就是白看",
        "它给你的是结论，还是通向结论的路？只给结论的当娱乐看",
        "三天后你还会想起它吗？想不起的，下次别再给 20 分钟",
      ],
      verdict: { score: 30, grade: "信息亚健康", tone: "warn" },
    },
    balanced: {
      label: "均衡型样例", records: 180,
      userNote: "均衡型 · 6 品类均衡 · 时段分散",
      metrics: { entropy: 0.98, diversity: 0.82, repeat_rate: 0.13, night_ratio: 0.16, save_rate: 0.15 },
      category_dist: { "科技": 0.24, "知识": 0.22, "纪录": 0.20, "生活": 0.16, "娱乐": 0.10, "游戏": 0.08 },
      psych: "TYPE: 信息均衡型\n"
        + "FINDING: 你这 180 条记录里，「科技」占 24%，《编程实战｜从零开始》这类东西反复出现。出现最多的是「数码测评局」，8 条。\n"
        + "COST: 结构上没明显短板，真正的代价是浅：46 个人、100 个标题，最常看的「数码测评局」也只有 8 条——你换得很勤，但没有一个人被你真正跟住。\n"
        + "MISMATCH: 你问有没有偏。题材上确实没偏——最多的「科技」也只占 24%；偏的是时段：晚上 18–22 点一段就有 69 条，占全天的最大头。\n"
        + "TURN: 从你最少看的那个分区里挑一条，把唯一的那块缺口补上。",
      evidence: {
        total: 180, days_span: 28, distinct_titles: 100, repeat_ratio: 0.444,
        topic_clusters: [],
        hour_slots: [
          { slot: "午间 12–14 点", n: 27, cat: "科技", cat_n: 8 },
          { slot: "下午 14–18 点", n: 55, cat: "知识", cat_n: 12 },
          { slot: "晚上 18–22 点", n: 69, cat: "科技", cat_n: 17 },
          { slot: "深夜 22–2 点", n: 29, cat: "科技", cat_n: 12 },
        ],
      },
      resources: [
        { who: "谈三圈", tag: "第一站 · 先看点好看的", step: 1, real: true, demo: true, platform: "B站",
          fans_text: "83.6 万", why: "6 个品类都没超过 25%，缺一个能跟到底的系列",
          video: { title: "芯片制造详解01: 从沙子到晶圆｜芯片国产化之路有哪些坎", url: "https://www.bilibili.com/video/BV1Lf4y1V7uT",
                   duration: "11:52", play_text: "119 万", fav_text: "3.0 万", fav_rate: 0.025 } },
        { who: "空山猎人", tag: "第二站 · 把这件事讲透", step: 2, real: true, demo: true, platform: "B站",
          fans_text: "103 万", why: "你已经知道芯片重要，这一条把产业链从头讲一遍",
          video: { title: "【电力帝国】SK海力士人均320万年终奖？从光刻机到核电站", url: "https://www.bilibili.com/video/BV1STLU6oEk1",
                   duration: "32:48", play_text: "70.2 万", fav_text: "1.2 万", fav_rate: 0.0173 } },
        { who: "本子在隔壁", tag: "第三站 · 换一副眼镜", step: 3, real: true, demo: true, platform: "B站",
          fans_text: "137 万", why: "你 6 个品类里没有社会学——这一站换了看人的角度",
          video: { title: "他人的「凝视」，是怎么毁掉你的？硬核社会学带你找回自己的「主角感」！", url: "https://www.bilibili.com/video/BV1Dz421z7r2",
                   duration: "10:03", play_text: "710 万", fav_text: "25.9 万", fav_rate: 0.0365 } },
        { who: "星球研究所", tag: "第四站 · 再开一扇门", step: 4, real: true, demo: true, platform: "B站",
          fans_text: "580 万", why: "你每样都碰一点，这一条给你一条能看完整的地理线索",
          video: { title: "100年来，中国做了什么？——以地理的视角", url: "https://www.bilibili.com/video/BV1cg41137ZW",
                   duration: "10:16", play_text: "693 万", fav_text: "28.2 万", fav_rate: 0.0407 } },
        { who: "Linvo说宇宙", tag: "第五站 · 顺手多带一个", step: 5, real: true, demo: true, platform: "B站",
          fans_text: "154 万", why: "天文在你 6 个品类里是零",
          video: { title: "走到宇宙的尽头，外面还有什么？【宇宙杂谈】", url: "https://www.bilibili.com/video/BV1t8tq6xEm2",
                   duration: "10:58", play_text: "131 万", fav_text: "2.1 万", fav_rate: 0.0157 } },
      ],
      plan: [
        "挑一个品类往深里走：把纪录类的某一个系列从第一集看到最后一集。",
        "每看完一条，用一句话写下它讲了什么。写不出说明这条没看进去。",
        "每周留一个晚上不看新的，只回看这周存下的东西。",
      ],
      check: "一个月后看这 6 个品类里，有没有一个明显变厚；没有就是还在平摊。",
      method: [
        "看完能一句话说出你原来不知道的东西吗？说不出就是白看",
        "它给你的是结论，还是通向结论的路？只给结论的当娱乐看",
        "三天后你还会想起它吗？想不起的，下次别再给 20 分钟",
      ],
      verdict: { score: 83, grade: "信息均衡", tone: "good" },
    },
  };

  const $ = (id) => document.getElementById(id);
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

  const el = {
    chatLog: $("chatLog"), identityInput: $("identityInput"), startBtn: $("startBtn"),
    timeline: $("timeline"), timelineEmpty: $("timelineEmpty"), stepCount: $("stepCount"),
    sendBtn: $("sendBtn"), reportArea: $("reportArea"), downloadBtn: $("downloadBtn"),
    downloadWordBtn: $("downloadWordBtn"),
    expandReportBtn: $("expandReportBtn"), openReportBtn: $("openReportBtn"),
    samplePick: $("samplePick"), reportPick: $("reportPick"), clearDataBtn: $("clearDataBtn"),
    statusText: $("statusText"), statusDot: document.querySelector(".status-dot"),
    modeBadge: $("modeBadge"), startHint: $("startHint"), intakeHint: $("intakeHint"),
    reportCol: $("reportCol"), quickReplies: $("quickReplies"), skipIntake: $("skipIntake"),
    importBtn: $("importBtn"), importInput: $("importInput"), tmplLink: $("tmplLink"),
    fileInput: $("fileInput"), uploadBtn: $("uploadBtn"), fileList: $("fileList"), dropZone: $("dropZone"),
    cprog: $("cprog"), cprogTitle: $("cprogTitle"), cprogPct: $("cprogPct"),
    cprogFill: $("cprogFill"), cprogDetail: $("cprogDetail"),
    cprogCancelBtn: $("cprogCancelBtn"), cprogRetryBtn: $("cprogRetryBtn"),
  };
  let pendingFiles = [];

  if (ONLINE) {
    el.modeBadge.textContent = "已连接";
    fetch(API + "/api/task", { method: "OPTIONS" }).catch(() => {});
  } else {
    el.modeBadge.textContent = "离线预览";
  }

  /* ================= 阶段控制 =================
     intake  → 对话为主，边聊边了解用户
     running → 执行过程为主，对话缩小
     done    → 报告登场，流程收窄，对话保留
     分栏宽度全部交给 CSS（.app[data-phase]），不再用拖拽改内联样式。
  */
  const appEl = document.querySelector(".app");
  function exitReportFocus() {
    if (!appEl || !appEl.classList.contains("report-focus")) return;
    appEl.classList.remove("report-focus");
    if (el.expandReportBtn) el.expandReportBtn.textContent = "放大";
  }
  function setPhase(p) {
    if (!appEl) return;
    appEl.setAttribute("data-phase", p);
    if (p !== "done") exitReportFocus();   // 重新开跑时退出「只看报告」，否则左右栏被藏着
  }

  /* ================= 两个交互小工具 =================
     ① 完成反馈按钮：收缩 → 打勾 → 迸开（照参考片的编排）
        · 按下后药丸宽度收成和高度一样、圆角 50%，按钮自己变成一个圆
        · 圆里先转一圈细环表示「在忙」，完成时环换成对勾，一笔画出来
        · 紧接着一圈小粒子沿圆周迸开，然后展开回原来的文字
     宽度收缩会把右边几个按钮一起拽过来，所以先插一个等宽空位把位置占住。 */
  var FB_TICK = '<svg class="fb-tick" viewBox="0 0 24 24" aria-hidden="true">'
    + '<path d="M5.6 12.7 L9.9 16.9 L18.4 7.7"/></svg>';

  function btnPending(btn) {
    if (!btn || btn.dataset.fbbusy) return null;
    btn.dataset.fbbusy = "1";
    var reduce = !!(window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches);
    var label = btn.textContent.trim();
    var w0 = btn.offsetWidth, h0 = btn.offsetHeight;
    if (!w0 || !h0) { delete btn.dataset.fbbusy; return null; }   // 还没布局出来，别硬来

    // 圆直径：跟着按钮行高走，略大一点才有「浮出来」的重量感，但不至于压住分隔线
    var d = Math.max(30, Math.round(h0 * 1.12));
    var dots = "";
    for (var i = 0; i < 10; i++) {
      dots += '<i class="fb-dot" style="--a:' + (i * 36) + 'deg;--i:' + i
        + ";--h:" + Math.round(d / 2 + 4) + 'px"></i>';
    }
    btn.innerHTML = '<span class="fb-label">' + label + "</span>"
      + '<span class="fb-orb" style="--d:' + d + 'px">'
      + '<span class="fb-ring"></span>' + FB_TICK + dots + "</span>";
    btn.classList.add("fb-morph");
    btn.setAttribute("aria-busy", "true");
    btn.title = label;

    var restored = false;
    function restore() {
      if (restored) return;
      restored = true;
      btn.classList.remove("fb-morph", "fb-ok", "fb-burst");
      btn.removeAttribute("aria-busy");
      setTimeout(function () {
        btn.textContent = label;
        delete btn.dataset.fbbusy;
      }, reduce ? 0 : 180);
    }

    return function done(doneText, hold) {
      btn.classList.add("fb-ok");                       // 环 → 勾（勾自己描出来）
      if (!reduce) setTimeout(function () { btn.classList.add("fb-burst"); }, 110);
      setTimeout(restore, (hold || 1200) + (reduce ? 0 : 180));
      if (doneText) btn.title = doneText;
    };
  }

  /* ⑥ 圆形扩散转场：从触发点漫开一层淡色，界面切换正好发生在被盖住的那一瞬间。
     半径现算（点到四角最远的那个角），不能用百分比——长页面盖不住。 */
  function circleReveal(x, y, fn) {
    var reduce = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (reduce) { fn(); return; }
    var veil = document.createElement("div");
    veil.className = "circle-veil";
    var r = Math.hypot(Math.max(x, window.innerWidth - x), Math.max(y, window.innerHeight - y));
    veil.style.setProperty("--cx", x + "px");
    veil.style.setProperty("--cy", y + "px");
    veil.style.setProperty("--r", r + "px");
    document.body.appendChild(veil);
    requestAnimationFrame(function () { veil.classList.add("grow"); });
    var fired = false;
    var once = function () { if (!fired) { fired = true; fn(); } };
    setTimeout(once, 160);
    setTimeout(function () { veil.classList.add("fade"); }, 300);
    setTimeout(function () { once(); veil.remove(); }, 560);
  }


  /* ================= 拖动调整各框边界 =================
     side / report：左右拖（改 flex-basis）
     timeline：上下拖（改执行过程高度）
     双击任一拖动条复位
  */
  (function initSplitters() {
    const colEl = document.querySelector(".columns");
    const clamp = (v, lo, hi) => Math.min(Math.max(v, lo), hi);
    document.querySelectorAll(".gutter, .hsplit").forEach((g) => {
      let drag = null;
      g.addEventListener("pointerdown", (e) => {
        if (!colEl || colEl.clientWidth < 821) return;
        const sideEl = document.querySelector(".side-col");
        const repEl = document.querySelector(".report-col");
        const tlEl = document.querySelector(".timeline-pane");
        drag = {
          edge: g.dataset.edge, x: e.clientX, y: e.clientY,
          side: sideEl.getBoundingClientRect().width,
          report: repEl.getBoundingClientRect().width,
          timeline: tlEl.getBoundingClientRect().height,
          total: colEl.clientWidth,
        };
        g.classList.add("dragging");
        document.body.classList.add("no-select");
        try { g.setPointerCapture(e.pointerId); } catch (err) {}
        e.preventDefault();
      });
      g.addEventListener("pointermove", (e) => {
        if (!drag) return;
        if (drag.edge === "side") {
          const hi = Math.max(240, Math.min(480, drag.total - 480));
          const w = clamp(drag.side + (e.clientX - drag.x), 210, hi);
          appEl.style.setProperty("--side-w", Math.round(w) + "px");
        } else if (drag.edge === "report") {
          const hi = Math.max(320, drag.total - 560);
          const w = clamp(drag.report - (e.clientX - drag.x), 300, hi);
          appEl.style.setProperty("--report-w", Math.round(w) + "px");
        } else {
          const centerH = document.querySelector(".center-col").getBoundingClientRect().height;
          const h = clamp(drag.timeline + (e.clientY - drag.y), 90, Math.max(120, centerH - 170));
          appEl.style.setProperty("--timeline-h", Math.round(h) + "px");
        }
      });
      const end = () => {
        if (!drag) return;
        drag = null;
        g.classList.remove("dragging");
        document.body.classList.remove("no-select");
      };
      g.addEventListener("pointerup", end);
      g.addEventListener("pointercancel", end);
      // 双击复位到该阶段的默认比例
      g.addEventListener("dblclick", () => {
        if (g.dataset.edge === "side") appEl.style.removeProperty("--side-w");
        else if (g.dataset.edge === "report") appEl.style.removeProperty("--report-w");
        else appEl.style.removeProperty("--timeline-h");
      });
    });
  })();

  let currentSample = "";
  let running = false, analyzed = false, dataReady = false;
  let intakeAnswers = [];      // 检测前对话里用户说的现状/目标
  let intakeBusy = false;
  let skippedIntake = false;   // 用户点了「跳过对话」
  const intakeHistory = [];    // 检测前对话（作为上下文给模型）

  /* 开始检测的门槛：数据源就绪 + 至少说了一轮（或主动跳过对话） */
  function updateStartState() {
    const spoke = intakeAnswers.length >= 1 || skippedIntake;
    const ready = dataReady && spoke && !running;
    el.startBtn.disabled = !ready;
    // 「跳过对话」只在「已经有数据」的时候才给：
    // 没有数据时跳过没有任何意义 —— 跳过去也没有东西可分析，只会让人以为按钮坏了。
    if (el.skipIntake) el.skipIntake.hidden = spoke || running || !dataReady;
    if (!el.startHint) return;
    if (running) el.startHint.textContent = "检测进行中…";
    else if (!dataReady) el.startHint.textContent = spoke
      ? "选一个数据来源就能开始"
      : "先选一个数据来源（采集/导入），再开始检测";
    else if (!spoke) el.startHint.textContent = "说一句就好，或者直接跳过";
    else el.startHint.textContent = intakeAnswers.length >= 2 ? "可以开始了" : "可以开始了，也可以再补一句目标";
  }
  const talkMemory = { lastTopic: "", lastReply: "" };
  let lastReportId = null;
  // 上次数据究竟怎么来的（抖音浏览器采集 / 扫码 / 用户导入）。
  // 后端统一按 imported 入库，前端如果只写「导入的记录」，用户会以为他传了个 CSV。
  let lastImportedLabel = "";

  let chatHistory = [];

  const biliBtn = $("biliBtn"), douyinBtn = $("douyinBtn");
  const sampleBtn = $("sampleBtn");

  const SAMPLE_INFO = {
    cocoon: "茧房型 · 180 条 · 娱乐游戏占 83% · 深夜 59%",
    balanced: "均衡型 · 180 条 · 6 分区均衡 · 收藏克制",
  };

  /* 离线演示入口：不联网、不登录，直接用仓库里的样例 CSV 跑完整链路。
     两种样例以前靠 window.confirm 二选一（确定=茧房型、取消=均衡型），
     用户很难理解「取消」居然也是一种选择，改成点开两张卡片直接选。 */
  const samplePick = $("samplePick");
  function loadSample(key) {
    currentSample = key;
    dataReady = true;
    analyzed = false;
    updateStartState();
    el.statusText.textContent = "样例数据已载入";
    sampleBtn.classList.add("active");
    biliBtn.classList.remove("active");
    douyinBtn.classList.remove("active");
    if (samplePick) { samplePick.hidden = true; samplePick.classList.remove("open"); }
    sampleBtn.classList.remove("picking");
    pushMsg("agent",
      `已载入内置样例：${SAMPLE_INFO[key]}。\n` +
      `数据来自仓库 samples/ 目录，用于离线演示和现场兜底。` +
      (intakeAnswers.length >= 2 ? "可以直接点「开始检测」了。" : "先在对话里说说你的情况，聊完就能开始。"));
  }
  if (sampleBtn) {
    sampleBtn.addEventListener("click", () => {
      if (!checkPrivacy()) return;
      if (!samplePick) { loadSample("cocoon"); return; }
      const opening = !samplePick.classList.contains("open");
      if (samplePick.hidden) {
        // 第一次点：先让「只露一条标题条」的收起态渲染一帧，下一帧再展开。
        // 不这么做浏览器不会补间，用户看到的是一下子蹦出来，没有「翻开一叠卡」的感觉。
        samplePick.hidden = false;
        samplePick.classList.remove("open");
        requestAnimationFrame(function () {
          requestAnimationFrame(function () { samplePick.classList.add("open"); });
        });
      } else {
        // 再点就折回去，收起态本身是可读的标题条，不是一块空白
        samplePick.classList.toggle("open", opening);
      }
      sampleBtn.classList.toggle("picking", opening);
    });
    if (samplePick) {
      samplePick.addEventListener("click", (e) => {
        const b = e.target.closest(".sample-opt");
        if (b && b.dataset.sample) loadSample(b.dataset.sample);
      });
    }
  }

  const PRIVACY_NOTICE =
    "📋 隐私声明与免责条款\n\n" +
    "1. 本工具仅用于分析你本人的信息摄入习惯，不收集、不存储、不传播他人数据。\n" +
    "2. 采集到的数据只在你自己电脑上分析；出报告后自动删除原始记录，只保留报告，不上传到任何第三方服务器。\n" +
    "3. 推荐使用「浏览器插件」方式（数据在本地处理），Cookie 方式需你自行承担风险。\n" +
    "4. 本工具不保存你的登录凭证，分析完毕即丢弃。\n" +
    "5. 你有权随时停止使用并要求删除数据。\n\n" +
    "点击「确定」表示你已阅读并同意以上条款。";

  function checkPrivacy() {
    if (localStorage.getItem("mw_agreed") === "1") return true;
    const ok = confirm(PRIVACY_NOTICE);
    if (ok) localStorage.setItem("mw_agreed", "1");
    return ok;
  }

  /* ---------- 采集时间范围选择弹窗（B站 / 抖音共用） ---------- */
  const biliMask = $("biliMask"), biliRangeGrid = $("biliRangeGrid");
  const biliGoLive = $("biliGoLive"), biliCancel = $("biliCancel");
  const biliGoDy = $("biliGoDy");
  let biliDays = 7;         // 弹窗里当前选中的范围（7 天≈平台能给到的上限）
  let rangeSource = "bili"; // 当前弹窗为谁服务："bili" | "dy"

  function biliDaysLabel() {
    return biliDays > 0 ? "最近 " + biliDays + " 天" : "全部历史";
  }
  function openRangeModal(source) {
    rangeSource = source;
    const isDy = source === "dy";
    $("biliTitle").textContent = isDy ? "采集抖音观看记录" : "采集 B站观看记录";
    $("biliLead").innerHTML = "先选择要采集<b>多长时间内</b>的记录——范围越小，采集越快。";
    // 这里原本有一段「平台只保留约 N 条 / 更早的记录很稀疏」的实测说明。
    // 那属于实现细节，摆在使用流程里只会干扰操作，已移除。
    const limEl = $("biliLimit");
    if (limEl) { limEl.innerHTML = ""; limEl.hidden = true; }
    biliGoLive.hidden = isDy;
    biliGoDy.hidden = !isDy;
    biliMask.hidden = false;
    // 每次打开都回到推荐档位，避免上次的选择被忽略
    biliDays = 7;
    biliRangeGrid.querySelectorAll(".range-row").forEach(c =>
      c.classList.toggle("active", c.dataset.days === "7"));
    syncRangeNow(false);
    // 弹窗刚取消 hidden 时还量不到高度，等一帧再把推荐档滚到正中间
    setTimeout(function () {
      centerRangeRow(biliRangeGrid.querySelector(".range-row.active"), false);
      syncWheel();
    }, 60);
  }
  function closeBiliModal() { biliMask.hidden = true; }

  /* ⑤ 惯性滚轮：滑到哪一格就选哪一格。
     上下两格的缩放/透明度由「离中心多远」算出来（--k 从 0 到 1），
     只写 CSS 变量不动布局；中央胶囊是独立的一层，滚动时它是不动的，
     所以看起来像数字在胶囊里翻，而不是胶囊跟着走。 */
  const RANGE_HINT = {
    1: "只看最近一天",
    3: "最近三天",
    7: "推荐",
    30: "最近一个月",
    90: "最近三个月",
    0: "全部历史",
  };

  function rangeTitle() {
    return biliDays > 0 ? "近 " + biliDays + " 天" : "全部历史";
  }
  function syncRangeNow(pulse) {
    const v = $("rangeNowValue"), h = $("rangeNowHint");
    if (!v) return;
    v.textContent = rangeTitle();
    if (h) h.textContent = RANGE_HINT[biliDays] || "";
    if (pulse) {
      v.classList.remove("tick-in");
      void v.offsetWidth;                 // 强制重排，动画才能重播
      v.classList.add("tick-in");
    }
  }
  function rangeRows() {
    return Array.prototype.slice.call(biliRangeGrid.querySelectorAll(".range-row"));
  }
  function centerRangeRow(row, smooth) {
    if (!row) return;
    const top = row.offsetTop - (biliRangeGrid.clientHeight - row.offsetHeight) / 2;
    biliRangeGrid.scrollTo({ top: Math.max(0, top), behavior: smooth ? "smooth" : "auto" });
  }
  let rangeTick = 0;
  function syncWheel() {
    const rows = rangeRows();
    if (!rows.length) return;
    const box = biliRangeGrid.getBoundingClientRect();
    if (!box.height) return;                      // 弹窗还没显示，量不到高度
    const mid = box.top + box.height / 2;
    let best = null, bestD = Infinity;
    rows.forEach(function (r) {
      const b = r.getBoundingClientRect();
      const d = Math.abs(b.top + b.height / 2 - mid);
      const k = Math.max(0, 1 - d / (b.height * 1.9));
      r.style.setProperty("--k", k.toFixed(3));
      if (d < bestD) { bestD = d; best = r; }
    });
    // 只有真正落到某一格上才改选中，滚动途中不来回跳
    if (best && bestD < 12) {
      const d = parseInt(best.dataset.days, 10) || 0;
      if (d !== biliDays) {
        biliDays = d;
        rows.forEach(function (r) { r.classList.toggle("active", r === best); });
        syncRangeNow(true);
      }
    }
  }
  let rangeSettleT = 0;
  biliRangeGrid.addEventListener("scroll", function () {
    if (rangeTick) return;
    rangeTick = requestAnimationFrame(function () { rangeTick = 0; syncWheel(); });
    // 惯性停下来之后再确认一次，免得高速滑过时来回切档
    clearTimeout(rangeSettleT);
    rangeSettleT = setTimeout(syncWheel, 140);
  }, { passive: true });

  biliRangeGrid.addEventListener("click", (e) => {
    const row = e.target.closest(".range-row");
    if (!row) return;
    biliDays = parseInt(row.dataset.days, 10) || 0;
    rangeRows().forEach(function (r) { r.classList.toggle("active", r === row); });
    syncRangeNow(true);
    centerRangeRow(row, true);           // 点一下先滚到正中间，跟滚轮手感一致
  });
  // 键盘也能滚：上下键换一档，回车交给默认的按钮行为
  biliRangeGrid.addEventListener("keydown", function (e) {
    if (e.key !== "ArrowDown" && e.key !== "ArrowUp") return;
    const rows = rangeRows();
    let i = rows.findIndex(function (r) { return r.classList.contains("active"); });
    i = Math.min(rows.length - 1, Math.max(0, i + (e.key === "ArrowDown" ? 1 : -1)));
    e.preventDefault();
    rows[i].focus();
    rows[i].click();
  });
  biliCancel.addEventListener("click", closeBiliModal);
  biliMask.addEventListener("click", (e) => { if (e.target === biliMask) closeBiliModal(); });

  /* 主路径：CDP 直采。不装插件、不粘 cookie，只要求浏览器登录过 B站 + 开过「允许远程调试」。 */
  biliGoLive.addEventListener("click", async () => {
    closeBiliModal();
    const days = biliDays;
    await discardPreviousData();
    pushMsg("user", "采集 B站「" + biliDaysLabel() + "」的观看记录");
    const p = pushMsg("agent", "正在连接浏览器…", true);
    const stopProg = startProgress(p);
    try {
      const r = await fetch(API + "/api/bilibili/live/collect", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ days: days }),
      });
      const d = await r.json();
      p.classList.remove("typing");
      if (stopProg) stopProg();

      if (d.ok) {
        dataReady = true;
        updateStartState();
        el.statusText.textContent = "数据就绪";
        p.textContent = `采集完成：${d.count} 条` + (d.span ? `（${d.span}）` : "") +
          `。\n\n点「开始检测」出报告。`;
        cprogDone("B站采集完成", `${d.count} 条` + (d.span ? ` · ${d.span}` : ""));
        pushMsg("agent", "「开始检测」已点亮，点它出报告 🎉");
        return;
      }
      if (d.need_login) {
        p.textContent = "浏览器里的 B站 还没登录。\n\n" +
          "我已经把那个 B站 标签页留在前台了（没有关掉），你在里面登录一次，" +
          "然后回到本页再点「开始采集」——之后就不用再登录了。\n\n" +
          "如果那个页面明明显示已登录，说明调试连到的是浏览器的另一个用户配置：" +
          "在同一个浏览器窗口里登录一次即可。\n" +
          "（页面：" + (d.url || "?") + " · 返回码 " + (d.nav_code != null ? d.nav_code : "?") + "）";
        cprogError("需要先登录 B站", "在打开的 B站 页面登录后重试");
        return;
      }
      if (d.need_navigate) {
        p.textContent = "没能打开 B站 页面。\n\n" +
          "最可能是浏览器把新标签页拦了——看一下地址栏右边有没有「弹出式窗口已阻止」，" +
          "点允许后重试。\n\n地址：" + (d.url || "空白页");
        cprogError("B站页面没打开", "允许弹出窗口后重试");
        return;
      }
      if (d.need_retry) {
        p.textContent = "已经打开 B站 页面，但读取登录状态没成功（页面可能还在加载）。\n\n" +
          "等页面加载出来后，再点一次「开始采集」。";
        cprogError("B站页面还没准备好", "再点一次「开始采集」");
        return;
      }
      if (d.need_debug) {
        p.textContent = "浏览器还没允许调试连接。\n\n" +
          "① 新标签打开 edge://inspect/#remote-debugging\n" +
          "② 勾上「允许远程调试」\n" +
          "③ 回来再点一次「开始采集」\n\n" +
          "（浏览器如果这时弹出一个要求授权的浮窗，点「允许」即可；只需一次。）\n" +
          "原始提示：" + (d.error || "");
        cprogError("需要授权浏览器", "勾「允许远程调试」后重试");
        return;
      }
      p.textContent = "采集失败：" + (d.error || "未知原因");
      cprogError("B站采集失败", String(d.error || "").slice(0, 80));
    } catch (e) {
      p.classList.remove("typing");
      if (stopProg) stopProg();
      p.textContent = "连不上后端（" + (e && e.message ? e.message : e) + "）。请确认启动窗口还在。";
      cprogError("连不上后端", "重新启动一次服务再试");
    }
  });

  /* ---------- 大号进度条（画在「执行过程」框里） ----------
     采集时由后端 /api/collect/progress 给真实百分比（连接→登录→逐页拉取→整理→入库），
     这里每 0.7s 轮询一次推进；检测阶段由 SSE 的步骤数推进。
     对话里只留一行文字，不再把进度条塞进气泡。 */
  const CP = { last: -1, hideTimer: null, polling: false, phaseSwitched: false, retryFn: null };

  /* 进度条右下角的两个按钮：采集中的「取消」、失败后的「重试」。
     单独抽出来是因为四个状态函数（show/set/wait/done/error）都要管它们的显隐。 */
  function cprogActions(opts) {
    opts = opts || {};
    const cancel = !!opts.cancel;
    CP.cancelling = false;       // 每次重置状态都从「没在取消」开始
    if (el.cprogCancelBtn) {
      el.cprogCancelBtn.hidden = !cancel;
      el.cprogCancelBtn.disabled = false;
      el.cprogCancelBtn.textContent = "取消采集";
    }
    if (el.cprogRetryBtn) {
      el.cprogRetryBtn.hidden = !opts.retry;
      el.cprogRetryBtn.disabled = false;
      el.cprogRetryBtn.textContent = "重试";
    }
    CP.retryFn = typeof opts.retry === "function" ? opts.retry : null;
  }

  const CP_STAGE = {
    connect: "正在连接浏览器",
    identity: "正在确认登录状态",
    bili_history: "正在读取B站观看历史",
    bili_fav: "正在读取B站收藏夹",
    convert: "正在整理与去重",
    ingest: "正在写入数据",
  };

  /* 采集发生在「还在地盘页」的阶段，那时执行过程框是收起来的（intake 阶段 display:none），
     大进度条会看不见。所以一开采集就把它展开；采完没在检测的话再收回去。 */
  function cprogRestorePhase() {
    if (!CP.phaseSwitched) return;
    CP.phaseSwitched = false;
    if (running) return;
    setPhase(analyzed ? "done" : "intake");
  }

  function cprogShow(title, detail, opts) {
    if (!el.cprog) return;
    clearTimeout(CP.hideTimer);
    el.cprog.hidden = false;
    el.cprog.classList.remove("is-done", "is-error", "is-wait");
    cprogActions(opts);          // 采集中才显示「取消」；普通任务不显示
    if (title) el.cprogTitle.textContent = title;
    CP.last = -1;
    el.cprogFill.style.width = "0%";
    el.cprogPct.innerHTML = "0<i>%</i>";
    el.cprogDetail.textContent = detail || "准备中…";
    if (appEl && appEl.getAttribute("data-phase") === "intake") {
      setPhase("running");
      CP.phaseSwitched = true;
    }
  }

  function cprogSet(pct, detail, title) {
    if (!el.cprog || el.cprog.hidden) return;
    el.cprog.classList.remove("is-wait");
    if (title) el.cprogTitle.textContent = title;
    if (typeof pct === "number" && isFinite(pct)) {
      const n = Math.max(0, Math.min(100, Math.round(pct)));
      if (n > CP.last) CP.last = n;          // 只进不退，避免接口抖动时来回跳
      el.cprogFill.style.width = CP.last + "%";
      el.cprogPct.innerHTML = CP.last + "<i>%</i>";
    }
    if (detail) el.cprogDetail.textContent = detail;
  }

  /* 不知道总时长时（例：等用户在自己浏览器里操作）：跑马灯条纹，别假装有百分比 */
  function cprogWait(title, detail, opts) {
    if (!el.cprog) return;
    clearTimeout(CP.hideTimer);
    el.cprog.hidden = false;
    el.cprog.classList.remove("is-done", "is-error");
    el.cprog.classList.add("is-wait");
    cprogActions(opts);
    if (title) el.cprogTitle.textContent = title;
    el.cprogPct.innerHTML = "…";
    if (detail) el.cprogDetail.textContent = detail;
    if (appEl && appEl.getAttribute("data-phase") === "intake") {
      setPhase("running");
      CP.phaseSwitched = true;
    }
  }

  function cprogDone(title, detail) {
    if (!el.cprog) return;
    el.cprog.hidden = false;
    el.cprog.classList.remove("is-wait", "is-error");
    el.cprog.classList.add("is-done");
    cprogActions({});
    if (title) el.cprogTitle.textContent = title;
    CP.last = 100;
    el.cprogFill.style.width = "100%";
    el.cprogPct.innerHTML = "100<i>%</i>";
    if (detail) el.cprogDetail.textContent = detail;
    clearTimeout(CP.hideTimer);
    CP.hideTimer = setTimeout(() => {
      el.cprog.hidden = true;
      cprogRestorePhase();
    }, 3200);
  }

  function cprogError(title, detail, opts) {
    if (!el.cprog) return;
    el.cprog.hidden = false;
    el.cprog.classList.remove("is-wait", "is-done");
    el.cprog.classList.add("is-error");
    cprogActions({ retry: (opts || {}).retry });
    if (title) el.cprogTitle.textContent = title;
    el.cprogPct.innerHTML = "!";
    el.cprogDetail.textContent = detail || "出错了";
    clearTimeout(CP.hideTimer);
    // 带「重试」时多留一会儿，6 秒关掉的话用户根本来不及点
    const wait = (opts && typeof opts.retry === "function") ? 30000 : 6000;
    CP.hideTimer = setTimeout(() => {
      el.cprog.hidden = true;
      cprogRestorePhase();
    }, wait);
  }

  /* 「取消采集」：抖音翻上千页要好几分钟，以前只能等或关窗口（关窗口已采的数据全丢）。
     现在点了就把标志传到后端，翻页循环下一轮停，已采部分照常入库。 */
  if (el.cprogCancelBtn) {
    el.cprogCancelBtn.addEventListener("click", async () => {
      el.cprogCancelBtn.disabled = true;
      el.cprogCancelBtn.textContent = "取消中…";
      CP.cancelling = true;
      try {
        await fetch(API + "/api/collect/cancel", { method: "POST" });
        if (el.cprogDetail) {
          el.cprogDetail.textContent = "正在停止：当前这页读完就收尾，已采到的数据会保留…";
        }
      } catch (e) {
        el.cprogCancelBtn.disabled = false;
        el.cprogCancelBtn.textContent = "取消采集";
      }
    });
  }

  /* 「重试」：失败时不用退回数据源重新选一遍，原参数重跑一次 */
  if (el.cprogRetryBtn) {
    el.cprogRetryBtn.addEventListener("click", () => {
      const fn = CP.retryFn;
      CP.retryFn = null;
      el.cprogRetryBtn.hidden = true;
      if (typeof fn === "function") fn();
    });
  }

  /* 采集要跑多久：以前进度条只报百分比，抖音 30 天要翻好几分钟，
     用户只能盯着一个不动的数字干等。这里用「已用时间 / 已完成比例」外推剩余。 */
  function fmtDur(sec) {
    sec = Math.max(0, Math.round(Number(sec) || 0));
    const m = Math.floor(sec / 60), s = sec % 60;
    return m ? `${m} 分 ${s} 秒` : `${s} 秒`;
  }

  function startProgress(p, opts) {
    if (p) p.classList.remove("typing");
    cprogShow("正在采集", "正在连接浏览器…", opts);
    CP.polling = true;
    let stopped = false;
    const timer = setInterval(async () => {
      if (stopped) return;
      try {
        const d = await fetch(API + "/api/collect/progress", { cache: "no-store" }).then((r) => r.json());
        if (stopped) return;
        if (d.stage === "done") { cprogDone("采集完成", d.detail || ""); return; }
        if (d.stage === "error") { cprogError("采集没成功", d.detail || ""); return; }
        const pct = Math.max(0, Math.min(100, d.pct || 0));
        const title = CP_STAGE[d.stage] || "正在采集";
        // 剩余时间只在进度真正推进后才有参考意义：pct 太小时外推会给出荒谬的大数字
        const used = Number(d.elapsed || 0);
        const eta = (pct >= 5 && pct < 99 && used > 3) ? Math.round(used * (100 - pct) / pct) : 0;
        const tail = used > 1
          ? ` · 已用 ${fmtDur(used)}${eta > 0 ? "，预计还需 " + fmtDur(eta) : ""}`
          : "";
        // 后面还有「整理入库」两段，别让界面停在 100% 等着
        const shown = CP.cancelling ? "正在停止，当前这页读完就收尾…" : (d.detail || "");
        cprogSet(Math.min(96, pct), shown + tail, CP.cancelling ? "正在停止采集" : title);
      } catch (e) { /* 轮询失败不打扰采集 */ }
    }, 700);
    return function stopProgress() {
      stopped = true; CP.polling = false;
      clearInterval(timer);
      if (!el.cprog || el.cprog.hidden) return;
      const finished = el.cprog.classList.contains("is-done") || el.cprog.classList.contains("is-error");
      if (!finished) {
        clearTimeout(CP.hideTimer);
        CP.hideTimer = setTimeout(() => {
          el.cprog.hidden = true;
          cprogRestorePhase();
        }, 1500);
      }
    };
  }

  /* ---------- 采完立刻把浏览器还回本页 ----------
     抖音会在你浏览器里另开标签页、B站插件在它自己的标签页里采集。
     跳到那边没问题，但不能把人扔在那儿：活干完（或干不成）马上切回来。 */
  let returningAt = 0;
  async function returnToApp(retry) {
    const now = Date.now();
    if (now - returningAt < 800) return false;    // 防抖：连着调也只跳一次
    returningAt = now;
    try { window.focus(); } catch (e) {}
    if (!ONLINE) return false;
    try {
      const d = await fetch(API + "/api/focus", { method: "POST", cache: "no-store" }).then((r) => r.json());
      if (d && d.ok) return true;
    } catch (e) { /* 下面还有一次兜底 */ }
    // 后端切不回来（浏览器没开调试授权）时，隔一下再用 window.focus 试一次
    if (retry !== false) {
      setTimeout(() => { try { window.focus(); } catch (e) {} }, 500);
    }
    return false;
  }

  biliBtn.addEventListener("click", () => {
    if (!checkPrivacy()) return;
    currentSample = "bilibili";
    biliBtn.classList.add("active"); douyinBtn.classList.remove("active");
    openRangeModal("bili");
  });
  /* ---------- 抖音扫码采集（浏览器插件协作） ---------- */
  const dyMask = $("dyMask"), dyQr = $("dyQr"), dyQrPh = $("dyQrPh");
  const dyTitle = $("dyTitle"), dySteps = $("dySteps");
  const dyCancel = $("dyCancel"), dyFallback = $("dyFallback");
  const dyAltToggle = $("dyAltToggle"), dyAltBody = $("dyAltBody");
  const dyCopy = $("dyCopy"), dyCopyNote = $("dyCopyNote");
  let dyTimer = null, dyDone = false, dySecs = 0, dyAltOpened = false;

  const DY_TEXT = {
    idle: ["等待开始", ""],
    waiting_qr: ["正在打开抖音…", "① 已打开抖音标签页   ② 等它把二维码传回来"],
    qr_ready: ["请用抖音 App 扫码", "① 已打开抖音   ② 扫码登录   ③ 自动采集"],
    waiting_scan: ["请用抖音 App 扫码登录", "① 已打开抖音   ② 扫码登录   ③ 自动采集"],
    collecting: ["登录成功，正在采集…", "① 已扫码   ② 采集中   ③ 自动导入"],
    importing: ["正在解析并写入…", "① 已扫码   ② 已采集   ③ 写入数据源"],
    ready: ["采集完成", "① 已扫码   ② 已采集   ③ 已就绪"],
    error: ["采集没成功", ""],
  };

  function dyRender(s) {
    const t = DY_TEXT[s.state] || ["处理中…", ""];
    dyTitle.textContent = t[0];
    dySteps.textContent = s.message || t[1];
    if (s.qr && dyQr.getAttribute("src") !== s.qr) {
      dyQr.src = s.qr;
      dyQr.hidden = false;
      dyQrPh.hidden = true;
    }
    if (s.state === "error") {
      dyQr.hidden = true;
      dyQrPh.hidden = false;
      dyQrPh.textContent = s.error || s.message || "未知错误";
      dyFallback.hidden = false;
    }
    // 迟迟等不到二维码：多半是没装采集助手
    if (s.state === "waiting_qr" && dySecs > 22 && dyQr.hidden) {
      dyQrPh.textContent =
        "没有收到抖音的二维码。\n\n" +
        "通常是浏览器里还没装「MiniWorkBuddy 数据采集助手」：\n" +
        "点左栏「安装浏览器插件」→ 解压 → 扩展页加载已解压的文件夹 → 刷新抖音页重试。\n\n" +
        "已经装了就关掉抖音标签页，重新点一次「抖音」。";
      dyFallback.hidden = false;
    }
  }

  function dyClose() {
    if (dyTimer) { clearInterval(dyTimer); dyTimer = null; }
    dyMask.hidden = true;
  }

  async function dyPoll() {
    dySecs += 1.5;
    try {
      const r = await fetch(API + "/api/douyin/login/status");
      const s = await r.json();
      dyRender(s);

      // 10 秒还没二维码 → 插件大概率没装，直接把备用路径摊开
      if (dySecs >= 10 && !s.qr && !dyAltOpened && s.state !== "ready" && s.state !== "error") {
        dyAltOpened = true;
        if (dyAltBody) dyAltBody.hidden = false;
        if (dyAltToggle) dyAltToggle.textContent = "收起";
        if (dyQrPh && !dyQrPh.hidden) {
          dyQrPh.textContent = "还没收到二维码";
        }
        if (dySteps) {
          dySteps.textContent = "插件可能没装或没生效 —— 用下面那条路，不用装任何东西";
        }
      }

      if (s.state === "ready" && !dyDone) {
        dyDone = true;
        if (dyTimer) { clearInterval(dyTimer); dyTimer = null; }
        setTimeout(dyClose, 700);
        applyImported(s.stats || {}, "抖音扫码采集");
      } else if (s.state === "error" && dyTimer) {
        clearInterval(dyTimer);
        dyTimer = null;
      } else if (s.state === "idle" && dyTimer) {
        clearInterval(dyTimer);
        dyTimer = null;
      }
    } catch (e) {
      if (dyTimer) { clearInterval(dyTimer); dyTimer = null; }
      dyRender({ state: "error", error: "无法连接本地服务：" + e });
    }
  }

  /* 主路径：优先连用户自己已登录的浏览器（它有你真实的登录态，抖音不当它是机器人）。
     连不上才退回弹窗里的授权指引 / 粘贴脚本 / 导入文件。 */
  let dyBusy = false;   // 采集进行中，避免连点造成两条采集抢同一条调试连接

  async function douyinStart(days) {
    if (!checkPrivacy()) return;
    if (dyBusy) {
      pushMsg("agent", "上一次采集还在跑，等它结束就好（通常十几秒）。");
      return;
    }
    dyDone = false;
    dySecs = 0;
    dyAltOpened = false;

    let live = null;
    try {
      live = await fetch(API + "/api/douyin/live/status").then((r) => r.json());
    } catch (e) { /* 本地服务异常 → 走兜底弹窗 */ }

    if (live && live.ready) {
      const label = live.ready_label || "浏览器";
      const rangeTxt = days > 0 ? "「最近 " + days + " 天」" : "「全部历史」";
      const p = pushMsg("agent", `正在连接你的 ${label}，读取抖音数据（范围：${rangeTxt}）…\n（抖音标签页一跑起来就会自动切回本页，剩下的读取在后台继续，不用盯着它）`, true);
      let decided = false;
      dyBusy = true;
      const stopProg = startProgress(p, { cancel: true });   // 采集中显示「取消采集」
      try {
        const r = await fetch(API + "/api/douyin/live/collect", {
          method: "POST", headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ browser: live.ready_id || "", days }),
        });
        const d = await r.json();
        p.classList.remove("typing");
        if (d.ok) {
          // 把三类来源各自采到多少条摆出来：用户才能确认「时间范围真的生效了」
          const c = d.counts || {};
          const bits = [];
          if (c.history) bits.push(`浏览 ${c.history}`);
          bits.push(c.liked ? `点赞 ${c.liked}` : "点赞 0");
          if (d.favorite_unsupported) {
            bits.push("收藏 0");
          } else {
            bits.push(c.favorite ? `收藏 ${c.favorite}` : "收藏 0");
          }
          if (d.cancelled) {
            // 中途取消：已经翻到的部分照常入库，别让用户以为白等了
            p.classList.remove("typing");
            p.textContent = `已取消采集，保留已读到的部分：${bits.join(" · ")}。\n` +
              "想要完整范围可以重新采一次（换更小的范围会快很多）。";
            cprogDone("已取消采集", `${bits.join(" · ")}，已采到的数据已保留`);
            returnToApp();
            applyImported(d, "抖音浏览器采集");
            return;
          }
          // 只报结果和下一步；翻页停止原因、时间口径这些实现细节不往界面上堆
          p.textContent = `已读到抖音数据（${rangeTxt}）：${bits.join(" · ")}。` +
            (d.favorite_unsupported ? "\n收藏这次没采集到，其余数据不受影响。" : "") +
            `\n正在解析…（浏览器已自动切回本页）`;
          cprogDone("抖音采集完成",
            `${bits.join(" · ")}，耗时 ${d.elapsed ? d.elapsed + "s" : "-"}，已切回本页`);
          returnToApp();
          applyImported(d, "抖音浏览器采集");
          return;
        }
        const emsg = String(d.error || "未知原因");
        if (d.need_login) {
          p.textContent = `抖音还没登录。已经在 ${label} 里打开抖音页面了，登录完再点一次「抖音」就行 —— 之后都不用再登录。`;
          cprogError("抖音还没登录", "在抖音页面扫码登录后，回到本页再点一次「抖音」");
          return;
        }
        // 连接层临时故障（调试连接被浏览器闲置关掉、重连后仍失败）：不弹授权引导，
        // 只让用户再点一次——这类错误重连一次基本就好了，弹引导反而把人吓住。
        // 授权失效：必须让用户重新勾一次「允许远程调试」。
        // 这种错误以前会落到下面「再点一次就好，不用重新授权」的分支里，
        // 结果用户点了好几次都失败，还以为是程序没修好。
        if (/调试会话|403|远程调试|DevToolsActivePort/i.test(emsg)) {
          p.textContent = "浏览器这边的调试授权失效了（后端重启、浏览器重启都会这样，不是数据问题）。\n\n" +
            "恢复只需一次：\n" +
            "① 地址栏输入 edge://inspect/#remote-debugging 回车\n" +
            "② 勾上「允许远程调试」\n" +
            "③ 回来再点一次「抖音」，选好时间范围\n\n" +
            "授权成功后，采集气泡里会写出「浏览 N 条 · 点赞 N 条」，看到数字才算真的采到了。\n\n原始提示：" + emsg;
          cprogError("需要重新授权浏览器", "edge://inspect 勾「允许远程调试」后，再点一次「抖音」");
          return;
        }
        if (/非套接字|连接已关闭|10038|10054|10053|10060|连接断开|socket|handshake|还在进行|超时|timeout/i.test(emsg)) {
          p.textContent = "读取时和浏览器的通信卡住了（多半是抖音页面刚打开还没醒，程序已自动重试过一次）。\n\n" +
            "再点一次「抖音」就好，不用重新授权、也不用换浏览器。\n\n原始提示：" + emsg;
          cprogError("浏览器响应超时", "再点「重试」即可，不用重新授权",
            { retry: () => douyinStart(days) });
          returnToApp();
          return;
        }
        p.textContent = "自动读取没成功：" + emsg +
          "\n\n下面给你两条备用路径，随便选一条都能拿到数据。";
        cprogError("自动读取没成功", emsg.slice(0, 90), { retry: () => douyinStart(days) });
        returnToApp();
      } catch (e) {
        p.classList.remove("typing");
        p.textContent = "连接浏览器失败：" + e + "\n下面给你备用路径。";
        cprogError("连接浏览器失败", String(e).slice(0, 90), { retry: () => douyinStart(days) });
        returnToApp();
      } finally {
        dyBusy = false;
        stopProg();
      }
      if (!decided) { /* 继续走兜底 */ }
    }

    // 兜底：弹窗给出「一次性授权」和「粘贴脚本」两条路
    dyMask.hidden = false;
    dyQr.hidden = true;
    dyQr.removeAttribute("src");
    dyQrPh.hidden = false;
    dyQrPh.textContent =
      "① 在你已登录抖音的浏览器里打开：\n" +
      "edge://inspect/#remote-debugging\n\n" +
      "② 勾上「允许远程调试」\n\n" +
      "③ 回来再点一次「抖音」";
    dyFallback.hidden = false;
    dyTitle.textContent = live && live.browsers && live.browsers.length
      ? "让你的浏览器允许读取（只需一次）"
      : "先装个浏览器再用";
    dySteps.textContent = "授权后就是全自动，不用扫码、不用选文件";
    if (dyAltBody) dyAltBody.hidden = false;
    if (dyAltToggle) dyAltToggle.textContent = "收起备用方案";
    dyAltOpened = true;

    pushMsg("agent",
      "抖音这条我换了做法：不再让程序另开一个浏览器（那样会被抖音当成机器人，二维码出不来），" +
      "而是直接连接你现在用的浏览器 —— 里面已经是你自己的登录态。\n\n" +
      "需要你做一次授权（仅一次）：\n" +
      "① 浏览器地址栏输入 edge://inspect/#remote-debugging 回车\n" +
      "② 勾上「允许远程调试」\n" +
      "③ 回来再点一次「抖音」\n\n" +
      "之后每次都是点一下就自动读数据。如果不想授权，弹窗下方有「复制采集脚本」，粘一次也行。");
  }

  douyinBtn.addEventListener("click", () => {
    if (!checkPrivacy()) return;
    douyinBtn.classList.add("active"); biliBtn.classList.remove("active");
    openRangeModal("dy");
  });

  biliGoDy.addEventListener("click", async () => {
    closeBiliModal();
    await discardPreviousData();
    const days = biliDays;
    $("dyRangeHint").textContent = "采集" + biliDaysLabel();
    douyinStart(days);
  });

  if (dyCancel) {
    dyCancel.addEventListener("click", () => {
      dyClose();
      fetch(API + "/api/douyin/login/cancel", { method: "POST" }).catch(() => {});
    });
  }
  if (dyFallback) {
    dyFallback.addEventListener("click", () => {
      dyClose();
      pushMsg("agent", "改用手动导入：选一个抖音导出的 .json，或者 9 列 CSV 都行。");
      if (el.importInput) el.importInput.click();
    });
  }

  /* 不装插件的备用路径：把采集脚本复制到剪贴板，用户粘到抖音页控制台 */
  if (dyAltToggle) {
    dyAltToggle.addEventListener("click", () => {
      dyAltBody.hidden = !dyAltBody.hidden;
      dyAltToggle.textContent = dyAltBody.hidden
        ? "没装插件？点这里用另一条路"
        : "收起";
    });
  }
  if (dyCopy) {
    dyCopy.addEventListener("click", async () => {
      const btn = dyCopy;
      const old = btn.textContent;
      btn.disabled = true;
      btn.textContent = "正在准备…";
      try {
        const r = await fetch((ONLINE ? API : "") + "/douyin_console.js", { cache: "no-store" });
        if (!r.ok) throw new Error("HTTP " + r.status);
        // 把弹窗里选的时间范围写进脚本：控制台脚本读 window.__MW_DAYS__
        const text = "window.__MW_DAYS__ = " + biliDays + ";\n" + (await r.text());
        let copied = false;
        try {
          await navigator.clipboard.writeText(text);
          copied = true;
        } catch (e) {
          // 非 https 或没有剪贴板权限 → 退回选中文本让用户手动复制
          const ta = document.createElement("textarea");
          ta.value = text;
          ta.style.cssText = "position:fixed;left:-9999px;top:0";
          document.body.appendChild(ta);
          ta.select();
          copied = document.execCommand("copy");
          ta.remove();
        }
        btn.textContent = copied ? "已复制 ✓" : "复制失败，请手动选中";
        dyCopyNote.textContent = copied
          ? "去抖音页面按 Ctrl+V 回车，二维码会自动回到这个弹窗。"
          : "自动复制被浏览器拦了，请打开 http://127.0.0.1:8000/douyin_console.js 手动全选复制。";
      } catch (e) {
        btn.textContent = "复制失败";
        dyCopyNote.textContent = "拿不到脚本：" + e + "。可以直接打开 http://127.0.0.1:8000/douyin_console.js 复制。";
      }
      setTimeout(() => { btn.disabled = false; btn.textContent = old; }, 2600);
    });
  }
  /* ================= 导入任意平台的观看记录 ================= */
  function decodeCsv(buf) {
    // Excel 导出的 CSV 常见 GBK，先按 UTF-8 严格解码，失败再退回 GBK
    try {
      return new TextDecoder("utf-8", { fatal: true }).decode(buf);
    } catch (e) {
      try { return new TextDecoder("gbk").decode(buf); } catch (e2) {
        return new TextDecoder("utf-8").decode(buf);
      }
    }
  }

  function importStats(d) {
    const bits = [`${d.count} 条记录`];
    if (d.span) bits.push(`跨度 ${d.span}`);
    if (d.categories) bits.push(`${d.categories} 个分类`);
    if (d.platforms && d.platforms.length) bits.push(`平台 ${d.platforms.join("/")}`);
    return bits.join(" · ");
  }

  /* 数据就绪后的统一收尾：扫码采集和文件导入共用，保证两条入口体验一致 */
  function applyImported(d, sourceLabel) {
    currentSample = "imported";
    lastImportedLabel = sourceLabel || "导入的记录";
    dataReady = true;
    analyzed = false;
    el.statusText.textContent = (sourceLabel || "导入") + "数据就绪";
    [el.biliBtn, el.sampleBtn, el.douyinBtn].forEach((b) => b && b.classList.remove("active"));
    const warn = (d.warnings && d.warnings.length)
      ? "\n\n" + d.warnings.map((w) => "说明：" + w).join("\n")
      : "";
    pushMsg("agent",
      `${sourceLabel || "导入"}成功：${importStats(d)}。` +
      (d.category_preview && d.category_preview.length ? `\n分类：${d.category_preview.join("、")}` : "") +
      warn +
      "\n\n" + (intakeAnswers.length >= 1 || skippedIntake
        ? "「开始检测」已经点亮，点它出报告。"
        : "还差一步：在对话里说一句你的情况（或者点「跳过对话，直接检测」），「开始检测」就亮了。"));
    updateStartState();
  }

  async function uploadImport(file) {
    const p = pushMsg("agent", "正在解析 " + file.name + " …", true);
    try {
      const buf = await file.arrayBuffer();
      const text = decodeCsv(buf);
      const r = await fetch(API + "/api/import-records", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ csv_text: text, filename: file.name }),
      });
      const d = await r.json();
      p.classList.remove("typing");
      if (!d.ok) {
        p.textContent = "导入失败：" + (d.error || "未知错误") +
          "\n\n支持两种文件：\n" +
          "· 抖音导出工具生成的 .json —— 直接选，不用改\n" +
          "· 9 列 CSV：title,platform,category,duration_sec,watched_sec,watched_at,liked,saved,finished" +
          "\n点左边「下载导入模板 CSV」可以拿到一份可直接改的样例。";
        return;
      }
      applyImported(d, "导入");
    } catch (e) {
      p.classList.remove("typing");
      p.textContent = "导入请求失败：" + e;
    }
    el.chatLog.scrollTop = el.chatLog.scrollHeight;
  }

  if (el.importBtn && el.importInput) {
    el.importBtn.addEventListener("click", () => el.importInput.click());
    el.importInput.addEventListener("change", async () => {
      const f = el.importInput.files && el.importInput.files[0];
      el.importInput.value = "";
      if (!f) return;
      if (f.size > 8 * 1024 * 1024) { pushMsg("agent", "文件太大了（>8MB），请先精简一下。"); return; }
      await discardPreviousData();
      uploadImport(f);
    });
  }

  if (el.tmplLink) {
    el.tmplLink.addEventListener("click", () => {
      fetch(API + "/api/import-template").then((r) => r.blob()).then((b) => {
        const a = document.createElement("a");
        a.href = URL.createObjectURL(b);
        a.download = "minibuddy-import-template.csv";
        document.body.appendChild(a); a.click(); a.remove();
        setTimeout(() => URL.revokeObjectURL(a.href), 3000);
      }).catch(() => pushMsg("agent", "模板下载失败，请确认后端已启动。"));
    });
  }

  if (el.skipIntake) {
    el.skipIntake.addEventListener("click", () => {
      skippedIntake = true;
      if (el.intakeHint) el.intakeHint.textContent = "已跳过";
      el.quickReplies && (el.quickReplies.innerHTML = "", el.quickReplies.classList.remove("has-items"));
      pushMsg("agent", "好，那就直接看数据。想补充你的情况，随时在对话里说。");
      updateStartState();
    });
  }

  /* ================= UI 公共函数 ================= */
  function addStep(name, tool, desc) {
    el.timelineEmpty && el.timelineEmpty.remove();
    const card = document.createElement("div");
    card.className = "step-card";
    card.innerHTML = `<div class="step-node"></div><div class="step-head"><span class="step-name"></span><span class="step-tool"></span><span class="step-state"></span></div><div class="step-desc"></div>`;
    el.timeline.appendChild(card);
    requestAnimationFrame(() => card.classList.add("enter"));
    const set = (cls) => card.classList.remove("step-running", "step-done", "step-error") || card.classList.add(cls);
    const api = {
      setInfo(n, t, d) { card.querySelector(".step-name").textContent = n; card.querySelector(".step-tool").textContent = t; card.querySelector(".step-desc").textContent = d; },
      setState(s, txt) { card.querySelector(".step-state").textContent = txt; set("step-" + s); return card; },
      addData(json, cls) { const d = document.createElement("div"); d.className = "step-data" + (cls ? " " + cls : ""); d.textContent = json; card.appendChild(d); },
    };
    api.setInfo(name, tool, desc);
    return api;
  }

  function pushMsg(who, text, typing) {
    const wrap = document.createElement("div");
    wrap.className = "msg " + who;
    wrap.innerHTML = `<div class="msg-avatar">${who === "user" ? "你" : "BW"}</div><div class="msg-body"><div class="msg-name">${who === "user" ? "你" : "MiniWorkBuddy"}</div><p></p></div>`;
    const pEl = wrap.querySelector("p");
    pEl.textContent = typing ? "思考中" : text;
    if (typing) pEl.classList.add("typing");
    el.chatLog.appendChild(wrap); el.chatLog.scrollTop = el.chatLog.scrollHeight;
    return pEl;
  }

  /* 统一的二次确认弹窗：返回 Promise<boolean> */
  function askConfirm(message, opts) {
    opts = opts || {};
    return new Promise((resolve) => {
      const mask = $("confirmMask");
      if (!mask) { resolve(window.confirm(message)); return; }
      $("confirmTitle").textContent = opts.title || "需要你确认";
      $("confirmBody").textContent = message;
      $("confirmYes").textContent = opts.yes || "同意";
      $("confirmNo").textContent = opts.no || "取消";
      mask.hidden = false;
      const finish = (v) => {
        mask.hidden = true;
        $("confirmYes").onclick = null;
        $("confirmNo").onclick = null;
        resolve(v);
      };
      $("confirmYes").onclick = () => finish(true);
      $("confirmNo").onclick = () => finish(false);
    });
  }

  function setRunning(state) {
    running = state; el.startBtn.disabled = state;
    el.statusDot.classList.toggle("running", state);
    el.statusText.textContent = state ? "运行中" : "空闲";
  }

  const TOOL_NAMES = {
    planner: ["任务拆解", "Agent 自主规划步骤概览"],
    read_records: ["读取观看记录", "解析 CSV 并校验字段"],
    compute_metrics: ["计算五维指标", "调 C++ 引擎批量计算"],
    profile_psych: ["茧型诊断", "判定茧型并给出四段可核对的诊断"],
    search_resources: ["网上找博主", "按缺的方向搜真实 UP 主与视频"],
    make_chart: ["生成雷达图", "五维健康分 SVG"],
    make_report: ["组装报告", "拼装单文件 HTML"],
    write_document: ["生成文档", "落盘文档类成品"],
    create_summary: ["生成摘要", "基于检测结果生成结构化文档"],
    export_docx: ["导出 Word", "Markdown → .docx"],
    export_pptx: ["导出 PPT", "封面 + 要点 + 表格 → .pptx"],
    make_table: ["生成表格", "结构化数据 → Excel / CSV"],
    query_records: ["查询记录", "按分区/作者/时段做聚合统计"],
    read_file: ["读文件", "读取工作区里的文本文件"],
    answer_user: ["回复用户", "直接用文字回答，不生成文件"],
    ask_user: ["向用户追问", "缺少关键信息，等待用户确认"],
    finish: ["完成", ""],
  };

  /* 把检测前对话里用户说过的话压成任务原话，交给主循环自行理解 */
  function buildTaskText() {
    const said = intakeHistory.filter((m) => m.role === "user").map((m) => m.content);
    return said.slice(-3).join("；");
  }

  /* 把检测前的对话压成一句「用户自述」，写进报告与画像 */
  function buildIdentity() {
    if (!intakeAnswers.length) return skippedIntake ? "匿名用户（跳过自述）" : "匿名用户";
    const parts = [];
    if (intakeAnswers[0]) parts.push(`现状自评：${intakeAnswers[0]}`);
    if (intakeAnswers[1]) parts.push(`期望目标：${intakeAnswers[1]}`);
    if (intakeAnswers[2]) parts.push(`补充：${intakeAnswers[2]}`);
    return parts.join("；");
  }

  /* ================= LIVE 模式（SSE 接后端） ================= */
  async function runLive() {
    if (running) return;
    if (!dataReady) { pushMsg("agent", "先选一个数据来源（左栏），再点「开始检测」。"); return; }
    setRunning(true); analyzed = false; el.sendBtn.disabled = true;
    setPhase("running");
    chatHistory = [];
    const identity = buildIdentity();
    el.timeline.innerHTML = "";
    el.reportArea.innerHTML = `<div class="report-empty"><div class="empty-line"></div><p>分析进行中，报告即将生成…</p></div>`;
    el.downloadBtn.disabled = true;
    if (el.downloadWordBtn) el.downloadWordBtn.disabled = true;
    [el.expandReportBtn, el.openReportBtn].forEach((b) => { if (b) b.disabled = true; });
    el.stepCount.textContent = "0 步";
    cprogShow("正在执行任务", "任务已提交，等第一步结果…");
    const SRC_LABEL = { bilibili: "哔哩哔哩（已采集）", imported: lastImportedLabel || "导入的记录", cocoon: "内置样例·茧房型", balanced: "内置样例·均衡型" };
    pushMsg("agent", `开始分析。数据源：${SRC_LABEL[currentSample] || currentSample || "未选择"}。\n执行过程会实时显示在下方。`);
    el.startHint.textContent = "检测进行中…";

    let resp;
    try {
      resp = await fetch(API + "/api/task", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          identity, task: buildTaskText(), sample: currentSample,
          // 检测阶段也要遵守用户在弹窗里选的时间范围（样例数据不适用）
          days: (currentSample === "cocoon" || currentSample === "balanced") ? 0 : biliDays,
        }),
      });
    } catch (e) {
      setRunning(false);
      // 关键：用户已经采集了真实数据时，绝不能悄悄拿「写死的演示数据」顶上去。
      // 那样右栏会渲染出一份每次都一模一样的报告，看起来像「缓存」或「筛选没生效」，
      // 实际是后端根本没连上 —— 这一条坑过很多次。
      if (currentSample === "bilibili" || currentSample === "imported") {
        cprogError("后端没连上，报告没有更新",
          "双击 minibuddy\\run.bat 重新启动后端，再点一次「开始检测」");
        el.reportArea.innerHTML =
          '<div class="report-empty"><p><b>后端没连上，这次没有生成新报告。</b><br>' +
          '右栏现在显示的是上一次的结果，不是这次的数据。</p></div>';
        el.downloadBtn.disabled = true;
        if (el.downloadWordBtn) el.downloadWordBtn.disabled = true;
        el.startHint.textContent = "后端未连接";
        pushMsg("agent",
          "后端连不上，所以这次**没有**重新分析，右栏还是上一次的报告。\n\n" +
          "· 常见原因：那个黑色控制台窗口被关掉了\n" +
          "· 处理：双击 `启动.bat`（或 `minibuddy\\run.bat`）重新起服务，再点「开始检测」\n\n" +
          "我不会用演示数据顶替你采集的记录 —— 那样出来的报告跟你的数据无关。");
        return;
      }
      pushMsg("agent", "后端没连上，先用内置样例演示流程（这些不是你采集的记录）。");
      runMock(); return;
    }
    if (!resp.ok) {
      setRunning(false);
      pushMsg("agent", "任务提交失败（HTTP " + resp.status + "）。这份报告没有更新，右栏是上一次的结果。");
      return;
    }
    const { task_id } = await resp.json();

    const es = new EventSource(API + "/api/stream/" + task_id);
    let stepCount = 0, t0 = performance.now();

    es.addEventListener("step_end", (ev) => {
      const d = JSON.parse(ev.data);
      stepCount++;
      const [name, desc] = TOOL_NAMES[d.tool] || [d.tool, ""];
      const s = addStep(name, d.tool, desc);
      s.setState("done", d.duration_ms + "ms");
      if (d.args) s.addData("参数 " + d.args, "args");   // 任务书要求：调用了什么
      if (d.summary) s.addData(d.summary);
      el.stepCount.textContent = stepCount + " 步";
      cprogSet(Math.min(93, 8 + stepCount * 14), name + " · " + (d.tool || ""), "正在执行任务");
    });

    // 后端提示（如时间范围无法裁剪、数据源无观看时间等）
    es.addEventListener("agent", (ev) => {
      try {
        const d = JSON.parse(ev.data);
        if (d.message) pushMsg("agent", d.message);
      } catch (e) {}
    });

    // 危险操作：Agent 停下来等用户点同意/取消
    es.addEventListener("confirm", (ev) => {
      let d = {};
      try { d = JSON.parse(ev.data); } catch (e) {}
      askConfirm(d.message || "Agent 要执行一个可能覆盖数据的操作，是否继续？",
        { title: "执行前确认", yes: "同意，继续", no: "取消" }
      ).then((ok) => {
        fetch(API + "/api/confirm", {
          method: "POST", headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ id: d.id, allow: ok }),
        }).catch(() => {});
        pushMsg("agent", ok ? "已同意，继续执行。" : "已取消该操作，原文件保持不动。");
      });
    });

    es.addEventListener("done", async (ev) => {
      const d = JSON.parse(ev.data);
      es.close();
      const elapsed = ((performance.now() - t0) / 1000).toFixed(1);
      const foot = document.createElement("div");
      foot.className = "timeline-foot";
      foot.textContent = `✅ 完成：${stepCount} 步 · ${elapsed}s · ${d.summary || ""}`;
      el.timeline.appendChild(foot);
      pushMsg("agent", `检测完成（${stepCount} 步 · ${elapsed}s）。报告已在右侧生成，可下载离线查看。`);
      cprogDone("检测完成", `${stepCount} 步 · ${elapsed}s，报告已生成`);
      analyzed = true; el.sendBtn.disabled = false;
      if (d.report_id) {
        showReport(d.report_id);
        loadReportHistory(d.report_id);   // 顺手刷新「历史报告」下拉，方便和上一份对比
      } else {
        el.reportArea.innerHTML = `<div class="report-empty"><p>${d.summary || "完成"}</p></div>`;
      }
      setRunning(false);
      setPhase("done");
      el.startHint.textContent = "已完成，可以就报告提问";
      el.identityInput.placeholder = "就报告结果自由提问…";

      // 【一次采集 → 一份报告 → 立刻清场】（用户 10-27 定）
      // 原始记录只服务这一次分析：报告一出来就删掉，按钮全部回到初始态。
      // 为什么必须「立刻删 + 复位」：数据留着会先弹一次「覆盖上次数据」的确认框，
      // 而且上一轮残留的 dataReady / active / 进度条会把下一次采集卡住——
      // 表现就是「再点采集，好像什么都没采到」。
      if (ONLINE && (currentSample === "bilibili" || currentSample === "imported")) {
        await autoCleanupAfterReport();
      } else {
        el.statusText.textContent = "样例数据就绪";
        pushMsg("agent", "这份是内置样例，可以直接再点一次「开始检测」，或改成另一种样例做对比。");
      }
    });

    es.addEventListener("failed", (ev) => {
      es.close();
      let msg = "检测未完成";
      try { msg = JSON.parse(ev.data).message || msg; } catch (e) {}
      pushMsg("agent", "检测终止：" + msg);
      cprogError("检测未完成", msg, { retry: () => runLive() });
      el.reportArea.innerHTML = `<div class="report-empty"><p style="color:#c2740a">未生成报告：${msg}</p></div>`;
      el.statusText.textContent = "已终止";
      setRunning(false);
      setPhase("done");
    });

    es.addEventListener("error", () => {
      es.close();
      if (running) { pushMsg("agent", "连接中断，已返回已有结果。"); cprogError("连接中断", "已返回已有结果，可重试", { retry: () => runLive() }); setRunning(false); }
    });
  }

  /* ================= MOCK 模式（降级） ================= */
  async function runMock() {
    if (running) return;
    setRunning(true); analyzed = false; el.sendBtn.disabled = true;
    setPhase("running");
    chatHistory = [];
    const s = SAMPLES[currentSample || "cocoon"];
    const userText = buildIdentity();
    el.timeline.innerHTML = "";
    el.reportArea.innerHTML = `<div class="report-empty"><div class="empty-line"></div><p>分析进行中…</p></div>`;
    el.downloadBtn.disabled = true;
    if (el.downloadWordBtn) el.downloadWordBtn.disabled = true;
    [el.expandReportBtn, el.openReportBtn].forEach((b) => { if (b) b.disabled = true; });
    el.stepCount.textContent = "0 / 0 步";
    pushMsg("agent", `开始分析「${s.label}」。（离线演示：内置样例，不联网）\n用户自述：${userText}`);

    const steps = [];
    const tick = () => { el.stepCount.textContent = `${steps.length} 步`; };
    const step = (n, t, d) => { const c = addStep(n, t, d); steps.push(c); return c; };

    step("任务拆解", "planner", "拆解为可执行子任务"); await sleep(600); steps[steps.length-1].setState("done",""); steps[steps.length-1].addData("→ 读取/算指标/心理画像/破壁/图表/报告"); tick();
    const r = step("读取记录", "read_records", "解析 CSV"); await sleep(500); r.setState("done",""); r.addData(`✓ ${s.records} 条 · 9 字段校验通过`); tick();
    const c = step("计算五维指标", "compute_metrics", "调 C++ 引擎"); await sleep(500); c.setState("done",""); c.addData(JSON.stringify(s.metrics,null,1)); tick();
    const p = step("茧型诊断", "profile_psych", "判定茧型并给出四段诊断"); await sleep(700); p.setState("done",""); p.addData("→ " + (parsePsych(s.psych).TYPE || s.psych.slice(0,40)) + " · " + (s.plan||[]).length + " 条动作"); tick();
    const sr = step("网上找博主", "search_resources", "按缺口方向搜真实视频"); await sleep(900);
    const _real = (s.resources||[]).filter(r=>r.real&&!r.alt).length;
    const _alt = (s.resources||[]).filter(r=>r.real&&r.alt).length;
    sr.setState("done",""); sr.addData("→ " + _real + " 站主推" + (_alt?` + ${_alt} 位备选`:"") + " · 均带真实视频链接"); tick();
    const ch = step("雷达图", "make_chart", "SVG"); await sleep(400); ch.setState("done",""); tick();
    const rp = step("组装报告", "make_report", "HTML"); await sleep(600); rp.setState("done",""); tick();

    const foot = document.createElement("div"); foot.className = "timeline-foot";
    foot.textContent = `✅ 完成：${steps.length} 步 · 报告已生成`;
    el.timeline.appendChild(foot);
    pushMsg("agent", `检测完成。结论「${s.verdict.grade}」，报告在右侧。`);
    analyzed = true; el.sendBtn.disabled = false;
    el.identityInput.placeholder = "就报告结果自由提问…";
    renderMockReport(s);
    // 演示数据必须一眼能认出来，否则用户会把它当成自己数据的分析结果
    el.reportArea.insertAdjacentHTML("afterbegin",
      '<div class="mock-banner">⚠️ 离线演示数据 · 不是你采集的记录，只用于展示界面</div>');
    el.downloadBtn.disabled = false;
    setRunning(false);
    setPhase("done");
    el.startHint.textContent = "已完成，可以就报告提问";
  }

  /* ================= MOCK 报告渲染 ================= */
  function healthValues(s) {
    const m = s.metrics;
    return [["视野广度",m.entropy],["内容多样",m.diversity],["作者多元",1-m.repeat_rate],["时段健康",1-m.night_ratio],["收藏克制",1-m.save_rate]];
  }
  function radarSVG(s, size=236) {
    const R=size*0.335, cx=size/2, cy=(size+34)/2-4, n=healthValues(s).length, pts=[];
    for (let i=0;i<n;i++){const a=-Math.PI/2+i*2*Math.PI/n; pts.push([cx+R*Math.cos(a),cy+R*Math.sin(a)]);}
    const good=s.verdict.tone==="good", fill=good?"#34d399":"#f59e0b", fs=good?"rgba(52,211,153,0.28)":"rgba(245,158,11,0.28)";
    let g="",sp="",lb="";
    for (const r of [0.25,0.5,0.75,1]) g+=`<polygon points="${pts.map(([x,y])=>(cx+(x-cx)*r)+","+(cy+(y-cy)*r)).join(" ")}" fill="none" stroke="${good?"#d9e9e0":"#eee0cc"}" stroke-width="1"/>`;
    sp=pts.map(([x,y])=>`<line x1="${cx}" y1="${cy}" x2="${x}" y2="${y}" stroke="${good?"#d9e9e0":"#eee0cc"}" stroke-width="1"/>`).join("");
    // 雷达图上的标签只放两个字：外侧顶点贴着画布边，四字标签会被裁掉一半
    const SHORT={"视野广度":"视野","内容多样":"多样","作者多元":"作者","时段健康":"时段","收藏克制":"收藏"};
    lb=healthValues(s).map((h,i)=>{const [x,y]=pts[i],lx=cx+(x-cx)*1.14,ly=cy+(y-cy)*1.14,an=lx<cx-6?"end":lx>cx+6?"start":"middle";return `<text x="${lx}" y="${ly}" font-size="9.5" fill="#4b5563" text-anchor="${an}" dominant-baseline="middle">${SHORT[h[0]]||h[0]}</text>`;}).join("");
    const dp=healthValues(s).map((h,i)=>{const [x,y]=pts[i];return (cx+(x-cx)*h[1]*0.94)+","+(cy+(y-cy)*h[1]*0.94);}).join(" ");
    return `<svg viewBox="0 0 ${size} ${size+34}" style="width:${size-14}px"><polygon points="${dp}" fill="${fs}" stroke="${fill}" stroke-width="2"/>${g}${sp}${lb}</svg>`;
  }
  /* 把 TYPE/FINDING/COST/MISMATCH/TURN 解析成对象；解析不出来返回 {}，让上层整段渲染 */
  function parsePsych(text) {
    const out = {};
    let cur = null;
    String(text || "").split(/\r?\n/).forEach((line) => {
      const m = /^(TYPE|FINDING|COST|MISMATCH|TURN)\s*[:：]\s*(.*)$/.exec(line.trim());
      if (m) { cur = m[1]; out[cur] = m[2].trim(); }
      else if (cur && line.trim()) out[cur] += line.trim();
    });
    return out;
  }
  function cocoonHTML(psych) {
    const p = parsePsych(psych);
    if (!p.TYPE) return `<div class="insight"><span class="tag">AI 推断</span>${psych}</div>`;
    const rows = [["FINDING", "数据里最反常的一条"], ["COST", "它在让你失去什么"],
                  ["MISMATCH", "你说的和数据哪里不一样"], ["TURN", "今晚先做这一件"]]
      .filter(([k]) => p[k])
      .map(([k, label]) => `<div class="diag-row"><div class="diag-k">${label}</div><div class="diag-v">${p[k]}</div></div>`)
      .join("");
    return `<div class="cocoon"><div class="cocoon-type">你的茧型：<b>${p.TYPE}</b></div>${rows}</div>`;
  }
  /* 你的茧长什么样：主题簇 + 时段。空数据返回空串，不硬凑。 */
  function cocoonBodyHTML(s) {
    const e = s.evidence || {};
    if (!e.total) return "";
    const qt = (t) => { t = String(t || "").trim(); return /[《》]/.test(t) ? t : `《${t}》`; };
    const total = e.total, distinct = e.distinct_titles || 0, rep = e.repeat_ratio || 0;
    let lead = "";
    if (distinct) {
      lead = rep >= 0.35
        ? `${total} 条记录，只有 <b>${distinct}</b> 个不同的标题——平均每个标题你看了 <b>${(total / distinct).toFixed(1)}</b> 遍。`
        : `${total} 条记录，覆盖 <b>${distinct}</b> 个不同标题，摊得比较开。`;
    }
    const clusters = (e.topic_clusters || []).filter(c => (c.share || 0) >= 0.05).slice(0, 3);
    const cards = clusters.map((c, i) => {
      const au = (c.authors || []).filter(Boolean);
      let who = "";
      if (au.length === 1) who = `全部来自同一个人：<b>${au[0]}</b>`;
      else if (au.length === 2) who = `只来自 2 个人：<b>${au[0]}</b>、<b>${au[1]}</b>`;
      else if (au.length) who = `来自 ${c.author_n || au.length} 个人，主要是 <b>${au[0]}</b>、<b>${au[1]}</b>`;
      const days = c.days
        ? `${e.days_span ? e.days_span + " 天里有 " : ""}<b>${c.days}</b> 天出现` : "";
      const titles = (c.titles || []).slice(0, 3).map(t => `<li>${qt(t)}</li>`).join("");
      return `<div class="cl-card"><div class="cl-h"><span class="cl-no">${i + 1}</span>`
        + `<b class="cl-name">${c.name}</b>`
        + `<span class="cl-n">${c.n} 条 · ${Math.round((c.share || 0) * 100)}%</span>`
        + `<span class="cl-d">${days}</span></div>`
        + (titles ? `<ul class="cl-t">${titles}</ul>` : "")
        + (who ? `<div class="cl-a">${who}</div>` : "") + `</div>`;
    }).join("");
    const slots = e.hour_slots || [];
    const slotHTML = slots.length
      ? `<div class="slot-box"><div class="slot-h">几点在看什么</div>`
        + slots.map(x => `<div class="sl-row"><span class="sl-name">${x.slot}</span>`
          + `<span class="sl-n">${x.n} 条</span>`
          + `<span class="sl-c">${x.cat} ${x.cat_n} 条（${Math.round(x.cat_n / x.n * 100)}%）</span></div>`).join("")
        + `</div>` : "";

    let close = "";
    if (clusters.length && slots.length) {
      const cover = clusters.reduce((a, c) => a + c.n, 0);
      const names = [];
      clusters.forEach(c => (c.authors || []).forEach(a => { if (a && !names.includes(a)) names.push(a); }));
      const big = slots.slice().sort((a, b) => b.n - a.n)[0];
      if (cover >= total * 0.5 && names.length) {
        close = `所以你的茧不是「爱看娱乐」这种笼统说法——是 ${names.length} 个人、${clusters.length} 种东西，在 <b>${big.slot}</b> 反复出现，占了你这 ${total} 条里的 <b>${cover}</b> 条。`;
      }
    }
    const noCluster = clusters.length ? ""
      : `<p class="cl-note">没有哪一类内容特别集中——下面是各时段的实际构成，偏的地方往往在时段，不在题材。</p>`;
    return `<p class="cl-lead">${lead}</p>${cards}${noCluster}${slotHTML}`
      + (close ? `<div class="cl-close">${close}</div>` : "");
  }

  /* 资源池：一条路之外的整张地图 */
  function poolHTML(pool) {
    const groups = pool || [];
    const total = groups.reduce((a, g) => a + (g.items || []).length, 0);
    if (!groups.length || total < 4) return "";
    const blocks = groups.map(g => {
      const rows = (g.items || []).map(it => {
        const v = it.video || {}, meta = [];
        if (it.fans_text) meta.push(`${it.fans_text}粉`);
        if (v.duration) meta.push(v.duration);
        if (v.play_text) meta.push(`${v.play_text}播放`);
        if (v.fav_rate) meta.push(`收藏率 ${(v.fav_rate * 100).toFixed(1)}%`);
        const qt = (t) => { t = String(t || "").trim(); return /[《》]/.test(t) ? t : `《${t}》`; };
        return `<div class="pool-li"><a class="pool-who" href="${it.space || v.url || "#"}" target="_blank">${it.who}</a>`
          + `<span class="pool-m">${meta.join(" · ")}</span>`
          + `<a class="pool-t" href="${v.url || "#"}" target="_blank">${qt(v.title)}</a></div>`;
      }).join("");
      return `<div class="pool-g"><div class="pool-h">${g.label}<span>${(g.items || []).length} 位</span></div>${rows}</div>`;
    }).join("");
    return `<p class="res-lead">上面那条路是「先看什么」，这里是一张地图——哪一栏顺眼就从哪一栏开始。每一条都过了同一套筛子：百万级播放、收藏率 ≥1%、原创号。</p>${blocks}`;
  }

  function renderMockReport(s) {
    const m=s.metrics, rows=healthValues(s).map(([l,v])=>`<tr><td>${l}</td><td class="bar-cell"><div class="bar ${v>0.5?"":"warn"}"><i style="width:${Math.round(v*100)}%"></i></div></td><td class="num">${Math.round(v*100)}%</td></tr>`).join("");
    const dist=Object.entries(s.category_dist).map(([k,v])=>`${k} ${Math.round(v*100)}%`).join(" · ");
    const plan=(s.plan||[]).map((p,i)=>`<li><span class="step">${i+1}</span>${p}</li>`).join("");
    const aim={1:"门槛最低：不换你爱看的形式，只换内容",2:"同一个领域，从「看个热闹」到「看懂」",
               3:"换的不再是题材，是解释世界的方式",4:"你从没碰过的方向，多开一扇窗",
               5:"万一前几站不合口味，从这里拐"};
    const head={1:"先看点好看的",2:"把这件事讲透",3:"换一副眼镜",4:"再开一扇门",5:"顺手多带一个"};
    const realRes=(s.resources||[]).filter(r=>r.real&&!r.alt).sort((a,b)=>(a.step||9)-(b.step||9));
    const altRes=(s.resources||[]).filter(r=>r.real&&r.alt);
    const res=realRes.map(r=>{
      const v=r.video||{};
      return `<li class="route-stop"><div class="route-h"><span class="route-no">${r.step||""}</span>`
        + `<span class="route-name">${head[r.step]||r.tag||"要看的人"}</span></div>`
        + `<div class="route-aim">${aim[r.step]||""}</div>`
        + `<div class="res-card"><div class="res-h"><b class="res-who">${r.who}</b>`
        + (r.fans_text?`<span class="res-fans">粉丝 ${r.fans_text}</span>`:"")
        + (r.space?`<a class="res-space" href="${r.space}" target="_blank">主页 ↗</a>`:"")
        + `</div><a class="res-v" href="${v.url||"#"}" target="_blank"><span class="res-open">打开 ↗</span>`
        + `<span class="res-vt">《${(v.title||"").replace(/^《|》$/g,"")}》</span>`
        + `<span class="res-meta">时长 ${v.duration||"--"} · ${v.play_text||"?"}播放`
        + (v.fav_text?` · 收藏 ${v.fav_text}（${((v.fav_rate||0)*100).toFixed(1)}%）`:"")+`</span></a>`
        + `<div class="res-why">${r.why||""}</div></div></li>`;
    }).join("");
    const altHtml=altRes.length
      ? `<p class="res-alt"><b>不合口味就换</b>：这一轮一共捞到 ${realRes.length+altRes.length} 位，`
        + `下面这些也过了一遍同样的筛子（百万播放、收藏率达标、原创号），点名字直接看他那条。<br>`
        + altRes.map(a=>`<a class="res-alt-a" href="${(a.video||{}).url||"#"}" target="_blank">${a.who}</a>`).join(" · ")
        + `</p>` : "";
    const check=s.check?`<div class="check"><b>怎么知道这四条有没有用</b><p>${s.check}</p></div>`:"";
    const method=(s.method&&s.method.length)
      ? `<div class="method"><div class="method-h">判断一条内容值不值得花时间</div>${s.method.map((x,i)=>`<div class="method-i"><span>${i+1}</span>${x}</div>`).join("")}</div>` : "";
    const sheet=document.createElement("div"); sheet.className="report-sheet";
    // 节号动态算：茧貌这一节在没有原始记录时会整段消失，写死编号会跳号
    let n = 1;
    const H = (t) => `<h4><span class="sec-no">${n++}</span>${t}</h4>`;
    const cocoonBody = cocoonBodyHTML(s);
    const poolBody = poolHTML(s.pool);
    const poolGroups = s.pool || [];
    const poolTotal = poolGroups.reduce((a, g) => a + (g.items || []).length, 0);
    sheet.innerHTML=`<div class="sheet-head"><h3>信息茧房检测报告</h3><div class="sheet-meta"><span>${s.label}</span><span>${new Date().toLocaleString("zh-CN")}</span></div></div>
      ${H("信息营养雷达图")}<div class="radar-wrap">${radarSVG(s)}</div>
      ${H("五维分数（客观事实）")}<table class="metrics">${rows}</table><p style="font-size:11.5px;color:#4b5563;margin-top:8px">品类：${dist}</p><p style="font-size:11.5px;color:#4b5563;margin-top:4px">判定：<b style="color:${s.verdict.tone==="good"?"#059669":"#d97706"}">${s.verdict.grade}</b>（${s.verdict.score}/100）</p>
      ${cocoonBody ? H("你的茧长什么样") + cocoonBody : ""}
      ${H(`茧型诊断 <span style="font-size:9.5px;color:#6d28d9;border:1px solid #6d28d955;border-radius:99em;padding:1px 7px;margin-left:4px">★核心</span>`)}${cocoonHTML(s.psych)}
      ${H("破壁方案（可直接照做）")}<ul class="plan">${plan}</ul>${check}${method}
      ${H(`破茧路线：${realRes.length} 站，从你现在的位置往外走`)}<p class="res-lead">下面不是「推荐清单」，是一条路：第一站用你熟悉的形式装新内容，越往后越陌生。每一条都标了粉丝数和收藏率——收藏率就是「看完的人愿不愿意存下来」。</p><ol class="route">${res}</ol>${altHtml}
      ${poolBody ? H(`资源池：${poolGroups.length} 个领域，${poolTotal} 位`) + poolBody : ""}
      <div class="sheet-foot">MiniWorkBuddy · 演示数据（内置样例，非真实记录；资源为真实检索示例）</div>`;
    el.reportArea.innerHTML=""; el.reportArea.appendChild(sheet);
  }
  function downloadMockReport(s) {
    const style=`body{font-family:"PingFang SC","Microsoft YaHei",sans-serif;background:#f3f4f6;margin:0;padding:40px 16px}.sheet{max-width:680px;margin:0 auto;background:#fff;border-radius:12px;padding:36px 40px;box-shadow:0 10px 30px rgba(0,0,0,.08)}h3{margin:0 0 6px;font-size:22px}.meta{font-size:12.5px;color:#4b5563;margin-bottom:20px}h4{font-size:14.5px;margin:22px 0 10px;border-left:3px solid #059669;padding-left:8px}table{width:100%;border-collapse:collapse;font-size:13.5px}td{padding:5px 6px;border-bottom:1px solid #e5e7eb}.bar{height:8px;border-radius:99px;background:#e5e7eb;overflow:hidden}.bar>i{display:block;height:100%;border-radius:99px;background:#059669}.bar.warn>i{background:#d97706}.num{width:60px;text-align:right;font-weight:700}.insight{background:#0f172a;color:#e2e8f0;border-radius:10px;padding:14px 16px;font-size:14px;line-height:1.85}ul.plan{list-style:none;padding:0;margin:0}ul.plan li{padding:7px 0 7px 20px;border-bottom:1px solid #f1f5f9;font-size:14px;line-height:1.6;position:relative}ul.plan li:before{content:"";position:absolute;left:2px;top:13px;width:7px;height:7px;border-radius:50%;background:#059669}.tag{display:inline-block;background:#10b98133;color:#6ee7b7;font-size:11.5px;padding:1px 8px;border-radius:99em;margin-right:6px}`;
    const sheet = el.reportArea.querySelector(".report-sheet");
    const html=`<!DOCTYPE html><html lang="zh-CN"><head><meta charset="UTF-8"><title>信息茧房检测报告</title><style>${style}</style></head><body><div class="sheet">${sheet ? sheet.innerHTML : ""}</div></body></html>`;
    const blob=new Blob([html],{type:"text/html;charset=utf-8"}),url=URL.createObjectURL(blob),a=document.createElement("a");
    a.href=url;a.download=`minibuddy-报告-${s.label}.html`;a.click();setTimeout(()=>URL.revokeObjectURL(url),3000);
  }

  /* ================= 下载按钮 ================= */
  /* 报告文件名别用时间戳 id（20261026-131615.html）——发给老师看着像临时文件 */
  function reportFileBase(rid) {
    const m = /^(\d{4})(\d{2})(\d{2})-(\d{2})(\d{2})/.exec(String(rid || ""));
    return m ? `信息茧房报告-${m[1]}-${m[2]}-${m[3]}-${m[4]}${m[5]}` : `信息茧房报告-${rid || "未命名"}`;
  }

  el.downloadBtn.addEventListener("click", () => {
    const done = btnPending(el.downloadBtn);
    if (!done) return;                       // 上一次还在走，别重复下载
    if (ONLINE && lastReportId) {
      const a = document.createElement("a");
      a.href = `${API}/api/artifact/${lastReportId}.html`;
      a.download = `${reportFileBase(lastReportId)}.html`;
      a.click();
    } else {
      downloadMockReport(SAMPLES[currentSample || "cocoon"]);
    }
    setTimeout(() => done("已下载 ✓"), 420);
  });

  /* 报告太小看不全：放大（收起左右两栏）或在新标签页打开 */
  if (el.expandReportBtn) {
    el.expandReportBtn.addEventListener("click", () => {
      const on = appEl.classList.toggle("report-focus");
      el.expandReportBtn.textContent = on ? "退出放大" : "放大";
    });
  }
  if (el.openReportBtn) {
    el.openReportBtn.addEventListener("click", () => {
      if (ONLINE && lastReportId) window.open(`${API}/api/artifact/${lastReportId}.html`, "_blank");
      else pushMsg("agent", "离线演示模式没有真实报告文件，检测完成后在右侧面板看就行。");
    });
  }

  /* 把某份报告显示到右栏：检测完成、历史下拉、刷新后恢复都走这一条路，
     免得三处各写一遍 innerHTML 和按钮启用逻辑。 */
  function showReport(rid) {
    if (!rid) return;
    lastReportId = rid;
    el.reportArea.innerHTML =
      `<iframe class="report-iframe" src="${API}/api/artifact/${rid}.html"></iframe>`;
    [el.downloadBtn, el.downloadWordBtn, el.expandReportBtn, el.openReportBtn]
      .forEach((b) => { if (b) b.disabled = false; });
    // 「当前是哪份报告」以前只在内存里，刷新页面就丢、右栏变空白。
    // 记到 localStorage，重新加载后能自己回到上次那份（答辩投屏时不会突然空一片）。
    try { localStorage.setItem("mw_last_report", rid); } catch (e) { /* 无痕模式忽略 */ }
  }

  /* 历史报告：workspace 里的报告都还在，只是以前界面上没有入口。
     「先看 7 天、再看 30 天」要把两份报告切着看，靠这个下拉。 */
  async function loadReportHistory(currentRid) {
    if (!ONLINE || !el.reportPick) return;
    try {
      const d = await fetch(API + "/api/reports", { cache: "no-store" }).then((r) => r.json());
      const items = d.items || [];
      el.reportPick.innerHTML = "";
      if (items.length <= 1) { el.reportPick.hidden = true; return; }
      items.forEach((it) => {
        const o = document.createElement("option");
        o.value = it.rid;
        o.textContent = `${it.label}${it.grade ? " · " + it.grade : ""}`;
        if (it.rid === currentRid) o.selected = true;
        el.reportPick.appendChild(o);
      });
      el.reportPick.hidden = false;
    } catch (e) { /* 列表拉不到不影响看当前报告 */ }
  }

  if (el.reportPick) {
    el.reportPick.addEventListener("change", () => {
      const rid = el.reportPick.value;
      if (!rid || !ONLINE) return;
      showReport(rid);
    });
  }

  /* 采集前先问一句：本机还留着上次的数据，这次采集会覆盖它 */
  /* 报告出来之后的清场：删原始记录（报告不删），界面回到「还没采集」的初始状态。
     只清数据和按钮，不动右侧报告，也不动已经聊过的对话——那个是上下文，不是脏状态。 */
  async function autoCleanupAfterReport() {
    let removed = [];
    try {
      const r = await fetch(API + "/api/cleanup", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ cats: ["records", "derived"] }),
      }).then(function (x) { return x.json(); });
      removed = (r && r.removed) || [];
    } catch (e) { /* 删不掉也要复位界面，否则下一次采集照样被卡住 */ }

    currentSample = "";
    dataReady = false;
    analyzed = false;
    [el.biliBtn, el.sampleBtn, el.douyinBtn].forEach(function (b) {
      if (b) b.classList.remove("active");
    });
    updateStartState();                       // 开始检测会重新变灰，等下一次采集
    el.statusText.textContent = "空闲";
    el.stepCount.textContent = "等待任务…";
    if (el.cprog) el.cprog.hidden = true;
    el.identityInput.placeholder = "可以继续追问这份报告，也可以重新采集做下一份";

    pushMsg("agent",
      (removed.length ? "已删除本次的原始记录：" + removed.join("、") + "。" : "本次的原始记录已清理。") +
      "报告保留在右侧，可以下载或继续追问。\n\n" +
      "要换时间范围再测一次，直接再点「📺 哔哩哔哩」采集就行——按钮和数据都已经回到初始状态。");
  }

  /* 开始新采集前，把上一次留下的原始记录清掉。
     为什么不再弹确认框：按现在的策略「一次采集 → 一份报告 → 立刻清场」，
     上一次的原始记录本来就没有保留价值（报告已经落盘了）。留着它只会在每次采集前
     弹一次「会覆盖 1276 条记录吗」，让人以为自己点错了什么。
     只删 records/derived，报告一份不动。 */
  async function discardPreviousData() {
    if (!ONLINE) return;
    let s = null;
    try {
      s = await fetch(API + "/api/data-status", { cache: "no-store" }).then((r) => r.json());
    } catch (e) { return; }
    if (!s || !s.has) return;
    const n = Object.values(s.rows || {}).reduce(function (a, b) { return a + (Number(b) || 0); }, 0);
    if (!n) return;
    try {
      await fetch(API + "/api/cleanup", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ cats: ["records", "derived"] }),
      });
    } catch (e) { return; }
    pushMsg("agent", `开始新的采集前，已自动清掉上一次留下的 ${n} 条原始记录（历史报告都还在）。`);
  }

  /* 手动清空：数据现在默认留着，得有个地方能删干净。
     删什么交给用户自己勾（②勾选联动）：父级「全部删除」与三个子项双向联动，
     部分选中时父级显示半选（indeterminate 只能用 JS 设）。 */
  const cleanMask = $("cleanMask");
  let cleanStat = null;        // /api/data-status 的结果：各类别到底有多少东西
  function cleanInputs() {
    return Array.prototype.slice.call(document.querySelectorAll("#cleanKids input[data-cat]"));
  }
  /* 数字跳变：勾一下就从 0 数到 3，比直接换字更容易被注意到 */
  function countUp(el, to) {
    const from = parseInt(String(el.textContent).replace(/[^\d]/g, ""), 10) || 0;
    if (from === to) return;
    const t0 = performance.now(), dur = 260;
    (function step(t) {
      const k = Math.min(1, (t - t0) / dur);
      const v = Math.round(from + (to - from) * (1 - Math.pow(1 - k, 3)));
      el.textContent = v;
      if (k < 1) requestAnimationFrame(step);
    })(t0);
  }
  function syncClean() {
    const kids = cleanInputs();
    const all = $("cleanAll");
    const on = kids.filter(function (k) { return k.checked; }).length;
    if (all) {
      all.checked = on === kids.length;
      all.indeterminate = on > 0 && on < kids.length;
    }

    // 第二、三处联动：汇总数字重算 + 按钮抬头变危险色
    const sel = {};
    kids.forEach(function (k) { if (k.checked) sel[k.dataset.cat] = 1; });
    const hasReports = !!sel.reports;
    const nEl = $("cleanSumN"), dEl = $("cleanSumDetail"), sum = $("cleanSum");
    if (nEl) countUp(nEl, on);
    if (dEl) {
      const bits = [];
      if (sel.records) {
        const rows = cleanStat && cleanStat.rows
          ? Object.keys(cleanStat.rows).reduce(function (a, f) { return a + (cleanStat.rows[f] || 0); }, 0)
          : 0;
        bits.push(cleanStat ? "原始记录 " + rows.toLocaleString("zh-CN") + " 条" : "原始记录");
      }
      if (sel.derived) bits.push(cleanStat ? "裁剪副本 " + (cleanStat.derived || 0) + " 个" : "裁剪副本");
      if (sel.reports) bits.push(cleanStat ? "报告 " + (cleanStat.reports || 0) + " 份" : "报告");
      dEl.textContent = bits.join(" · ");
    }
    if (sum) sum.classList.toggle("risky", hasReports);

    const yes = $("cleanYes");
    if (yes) {
      yes.disabled = on === 0;      // 一个都不勾就别让点
      yes.textContent = on === 0
        ? "删除"
        : (hasReports ? "删除 " + on + " 类（含报告）" : "删除 " + on + " 类");
    }
  }
  function flashCleanRow(input) {
    const row = input.closest(".check-row");
    if (!row) return;
    row.classList.remove("flash");
    void row.offsetWidth;                  // 强制重排，动画才能重播
    row.classList.add("flash");
  }
  if (el.clearDataBtn && cleanMask) {
    el.clearDataBtn.addEventListener("click", function () {
      if (!ONLINE) { pushMsg("agent", "离线演示模式没有本机数据要清。"); return; }
      cleanInputs().forEach(function (k) { k.checked = k.dataset.cat !== "reports"; });
      cleanStat = null;
      syncClean();
      cleanMask.hidden = false;
      // 各类别到底有多少条/份，拿到了再补进汇总（拿不到就只显示类别名）
      fetch(API + "/api/data-status", { cache: "no-store" })
        .then(function (r) { return r.json(); })
        .then(function (d) { cleanStat = d; syncClean(); })
        .catch(function () { /* 后端不可达时保持简版 */ });
    });

    const cleanAll = $("cleanAll");
    if (cleanAll) {
      cleanAll.addEventListener("change", function () {
        cleanInputs().forEach(function (k) {
          if (k.checked !== cleanAll.checked) {
            k.checked = cleanAll.checked;
            flashCleanRow(k);              // 闪一下，让用户看见是父级改的
          }
        });
        syncClean();
      });
    }
    cleanInputs().forEach(function (k) { k.addEventListener("change", syncClean); });
    $("cleanNo").addEventListener("click", function () { cleanMask.hidden = true; });
    cleanMask.addEventListener("click", function (e) { if (e.target === cleanMask) cleanMask.hidden = true; });

    $("cleanYes").addEventListener("click", async function () {
      const cats = cleanInputs().filter(function (k) { return k.checked; })
        .map(function (k) { return k.dataset.cat; });
      if (!cats.length) return;
      const yes = $("cleanYes");
      const done = btnPending(yes);
      if (!done) return;
      try {
        const r = await fetch(API + "/api/cleanup", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ cats: cats }),
        }).then(function (x) { return x.json(); });
        done("已删除 ✓", 700);
        setTimeout(function () { cleanMask.hidden = true; }, 480);
        const removed = r.removed || [];
        dataReady = false;
        if (currentSample === "bilibili" || currentSample === "imported") currentSample = "";
        [el.biliBtn, el.sampleBtn, el.douyinBtn].forEach(function (b) { if (b) b.classList.remove("active"); });
        updateStartState();
        el.statusText.textContent = "数据已清空";
        if (cats.indexOf("reports") >= 0) {
          lastReportId = null;
          el.reportArea.innerHTML =
            '<div class="report-empty"><div class="empty-line"></div><p>报告生成后会显示在这里</p></div>';
          [el.downloadBtn, el.downloadWordBtn, el.expandReportBtn, el.openReportBtn]
            .forEach(function (b) { if (b) b.disabled = true; });
          if (el.reportPick) { el.reportPick.innerHTML = ""; el.reportPick.hidden = true; }
          try { localStorage.removeItem("mw_last_report"); } catch (e) { /* 无痕模式忽略 */ }
        }
        pushMsg("agent", removed.length
          ? "已删除本机数据：" + removed.join("、") + "。" +
            (cats.indexOf("reports") >= 0
              ? "报告也一起删了，右栏已清空。"
              : "报告仍然保留，需要再检测就重新采集一次。")
          : "本机没有可删除的数据。");
      } catch (e) {
        done("删除失败", 1400);
        pushMsg("agent", "清空失败：" + (e && e.message ? e.message : e));
      }
    });
  }

  /* 下载 Word 版：真 .docx，WPS/Word 可直接打开编辑（用于粘进大作业文档） */
  if (el.downloadWordBtn) el.downloadWordBtn.addEventListener("click", async () => {
    if (!lastReportId) { pushMsg("agent", "还没有报告 ID，先跑一次检测。"); return; }
    const done = btnPending(el.downloadWordBtn);   // 生成 docx 要一两秒，必须给反馈
    if (!done) return;
    try {
      const r = await fetch(`${API}/api/report/${lastReportId}.docx`);
      const ct = r.headers.get("content-type") || "";
      if (!r.ok || ct.includes("application/json")) {
        let msg = "Word 版生成失败。";
        try { msg = (await r.json()).error || msg; } catch (e) {}
        done("生成失败", 1400);
        pushMsg("agent", msg);
        return;
      }
      const blob = await r.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `${reportFileBase(lastReportId)}.docx`;
      a.click();
      setTimeout(() => URL.revokeObjectURL(url), 3000);
      done("已生成 ✓");
    } catch (e) {
      done("生成失败", 1400);
      pushMsg("agent", "Word 版下载失败：" + e.message);
    }
  });

  /* ================= 开始检测 ================= */
  /* ⑥ 从这里扩散出去：点下去的位置当圆心，界面切换正好被那层淡色盖住，
     看到的是「我点的地方长出了下一屏」，而不是画面硬切一下。
     扩散有 160ms 的延迟，这期间再点一次会起两个任务，所以加一道时间锁。 */
  let startLock = 0;
  el.startBtn.addEventListener("click", () => {
    const now = Date.now();
    if (now - startLock < 800) return;
    startLock = now;
    const r = el.startBtn.getBoundingClientRect();
    circleReveal(r.left + r.width / 2, r.top + r.height / 2, () => {
      if (ONLINE) runLive(); else runMock();
    });
  });

  /* ================= 输入框拖拽 + 发送 ================= */
  const inputGrip = document.querySelector(".input-grip");
  let gripDrag = null;
  inputGrip.addEventListener("pointerdown", (e) => {
    gripDrag = { startY: e.clientY, startH: el.identityInput.offsetHeight };
    inputGrip.classList.add("dragging"); document.body.classList.add("no-select");
    try { inputGrip.setPointerCapture(e.pointerId); } catch (err) {}
    e.preventDefault();
  });
  inputGrip.addEventListener("pointermove", (e) => {
    if (!gripDrag) return;
    el.identityInput.style.height = Math.max(58, Math.min(260, gripDrag.startH + gripDrag.startY - e.clientY)) + "px";
  });
  const endGrip = () => { if (!gripDrag) return; gripDrag = null; inputGrip.classList.remove("dragging"); document.body.classList.remove("no-select"); };
  inputGrip.addEventListener("pointerup", endGrip); inputGrip.addEventListener("pointercancel", endGrip);

  el.sendBtn.addEventListener("click", sendFree);
  el.identityInput.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); sendFree(); }
  });

  const TEXT_EXTS = ["txt","md","markdown","csv","json","html","htm","xml","py","js","ts","java","c","cpp","h","hpp","css","scss","sql","log","yml","yaml","svg","go","rs","rb","php","sh","bat","ini","toml","vue","jsx","tsx","r","scala","kt","swift","dart","lua","pl","pm","tex","bib","env","gitignore","dockerfile","makefile"];
  function handleFiles(files) {
    for (const f of files) {
      if (f.size > 512 * 1024) { alert(`${f.name} 太大了（>512KB），请选小一点的文件`); continue; }
      const ext = (f.name.split(".").pop() || "").toLowerCase();
      const isText = TEXT_EXTS.includes(ext) || f.type.startsWith("text/") || f.type === "application/json";
      const reader = new FileReader();
      reader.onload = (e) => {
        pendingFiles.push({ filename: f.name, content: e.target.result, isText });
        renderFileList();
      };
      if (isText) reader.readAsText(f);
      else reader.readAsDataURL(f);
    }
  }
  function renderFileList() {
    el.fileList.innerHTML = "";
    pendingFiles.forEach((f, i) => {
      const tag = document.createElement("span");
      tag.className = "file-tag";
      tag.innerHTML = `📎 ${f.filename} <span class="remove" data-i="${i}">✕</span>`;
      el.fileList.appendChild(tag);
    });
    el.fileList.querySelectorAll(".remove").forEach((r) => {
      r.addEventListener("click", () => { pendingFiles.splice(+r.dataset.i, 1); renderFileList(); });
    });
  }
  el.uploadBtn.addEventListener("click", () => el.fileInput.click());
  el.fileInput.addEventListener("change", () => { handleFiles(el.fileInput.files); el.fileInput.value = ""; });
  el.dropZone.addEventListener("dragover", (e) => { e.preventDefault(); el.dropZone.classList.add("dragover"); });
  el.dropZone.addEventListener("dragleave", () => el.dropZone.classList.remove("dragover"));
  el.dropZone.addEventListener("drop", (e) => {
    e.preventDefault(); el.dropZone.classList.remove("dragover");
    if (e.dataTransfer.files.length) handleFiles(e.dataTransfer.files);
  });

  /* ================= 检测前的「了解你」对话 ================= */
  const QUICK = {
    1: ["每天刷两三个小时，刷完就忘", "刷得挺杂，但没留下什么", "主要睡前刷，白天还好"],
    2: ["想少刷一点", "想刷到的东西真能用上", "想少刷又能学到东西"],
  };

  function renderQuick() {
    const box = el.quickReplies;
    if (!box) return;
    const n = intakeAnswers.length;
    const items = n >= 2 ? [] : (QUICK[n + 1] || []);
    box.innerHTML = "";
    items.forEach((t) => {
      const b = document.createElement("button");
      b.type = "button";
      b.className = "quick-chip";
      b.textContent = t;
      b.addEventListener("click", () => {
        if (intakeBusy) return;
        pushMsg("user", t);
        sendIntake(t);
      });
      box.appendChild(b);
    });
    box.classList.toggle("has-items", items.length > 0);
  }

  const INTAKE = {
    greeting: "开始之前先聊两句，这比数据本身更重要。\n\n你自己怎么评价现在刷视频的状态？比如有没有「刷了两小时，回想起来一片空白」的时候？",
    second: (q) => `「${q}」——这个我记下了。\n\n再问一句（不想答也可以，直接点「开始检测」）：你更想要「少刷一点」，还是「刷到的东西真能用上」？`,
    done: () => "好，你的情况我大概清楚了。\n\n左边挑一个数据来源，点「开始检测」——我会把你的自述和真实记录放在一起看。",
  };

  function quoteOf(text) {
    const t = text.replace(/\s+/g, " ").trim();
    return t.length > 16 ? t.slice(0, 16) + "…" : t;
  }

  async function sendIntake(text) {
    if (intakeBusy) return;
    intakeBusy = true;
    intakeAnswers.push(text);
    intakeHistory.push({ role: "user", content: text });
    const n = intakeAnswers.length;
    if (el.intakeHint) el.intakeHint.textContent = n >= 2 ? "了解完成" : `已了解 ${n}/2`;
    const p = pushMsg("agent", "思考中", true);

    const tw = makeTypewriter(p, el.chatLog, (t, streaming) => renderRich(p, t, streaming));
    let reply = "";
    if (ONLINE) {
      try {
        // 了解阶段也走流式：用户打开页面第一眼看到的就是这里，
        // 这段不流式的话，他眼里的「优化」等于没发生过。
        const d = await chatStream({
          message: text, report_id: "", history: intakeHistory,
          page_state: { stage: "intake", step: n, sample: currentSample, analyzed: false },
        }, (t) => {
          if (p.classList.contains("typing")) {
            p.classList.remove("typing");
            p.classList.add("streaming");
            p.textContent = "";
          }
          tw.push(t);
        }, null);
        await tw.flush();
        reply = (d && d.reply) || "";
      } catch (e) { reply = ""; }
    }
    if (!reply) {
      tw.finishNow();
      reply = n === 1 ? INTAKE.second(quoteOf(text)) : INTAKE.done();
    }
    p.classList.remove("typing", "streaming");
    renderRich(p, reply, false);
    intakeHistory.push({ role: "assistant", content: reply });
    el.chatLog.scrollTop = el.chatLog.scrollHeight;
    intakeBusy = false;
    renderQuick();
    updateStartState();
  }

  /* 流式对话：逐帧读 SSE，边收边渲染。
     不用 EventSource：它只能 GET，发不了消息体；这里用 fetch + ReadableStream 手动解帧。 */
  async function chatStream(payload, onDelta, onTool) {
    console.log("[MiniWorkBuddy] → POST /api/chat/stream（流式）");
    const r = await fetch(API + "/api/chat/stream", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (!r.ok || !r.body) throw new Error("HTTP " + r.status);
    const reader = r.body.getReader();
    const dec = new TextDecoder("utf-8");
    let buf = "";
    const out = { reply: "", files: [], need_confirm: null };
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buf += dec.decode(value, { stream: true });
      let idx;
      while ((idx = buf.indexOf("\n\n")) >= 0) {
        const frame = buf.slice(0, idx);
        buf = buf.slice(idx + 2);
        let ev = "message", data = "";
        frame.split("\n").forEach((line) => {
          if (line.startsWith("event:")) ev = line.slice(6).trim();
          else if (line.startsWith("data:")) data += line.slice(5).trim();
        });
        if (!data) continue;
        let d = null;
        try { d = JSON.parse(data); } catch (e) { continue; }
        if (ev === "delta") {
          out.reply += d.t || "";
          if (onDelta) onDelta(d.t || "");
        } else if (ev === "tool") {
          if (onTool) onTool(d);
        } else if (ev === "done") {
          out.reply = d.reply || out.reply;
          out.files = d.files || [];
          out.need_confirm = d.need_confirm || null;
        } else if (ev === "error") {
          throw new Error(d.message || "对话失败");
        }
      }
    }
    return out;
  }

  /* ---------- 回复文本渲染 ----------
     AI 会写代码，但以前整段塞在 <p> 里：三反引号照抄、正文字体导致缩进对不齐，
     根本没法抄。这里把 ``` 代码块单独渲染成等宽块（带复制按钮），
     行内 `code` 和 **加粗** 也顺带处理。全部走 textContent 赋值，不拼 HTML 字符串，避免注入。 */
  function appendPlain(frag, text) {
    if (!text) return;
    // 先把 **加粗** 和 `行内代码` 切成片段，避免用 innerHTML 拼字符串
    const span = document.createElement("span");
    span.className = "txt";
    const re = /(\*\*[^*]+\*\*|`[^`\n]+`)/g;
    let last = 0;
    let m;
    while ((m = re.exec(text)) !== null) {
      if (m.index > last) span.appendChild(document.createTextNode(text.slice(last, m.index)));
      const tok = m[0];
      if (tok.startsWith("**")) {
        const b = document.createElement("b");
        b.textContent = tok.slice(2, -2);
        span.appendChild(b);
      } else {
        const c = document.createElement("code");
        c.className = "inline";
        c.textContent = tok.slice(1, -1);
        span.appendChild(c);
      }
      last = m.index + tok.length;
    }
    if (last < text.length) span.appendChild(document.createTextNode(text.slice(last)));
    frag.appendChild(span);
  }

  function renderRich(pEl, raw, streaming) {
    const text = raw || "";
    const frag = document.createDocumentFragment();
    // 按 ``` 切分：偶数段是普通文本，奇数段是代码块
    const parts = text.split("```");
    parts.forEach((seg, i) => {
      if (i % 2 === 0) {
        appendPlain(frag, seg);
        return;
      }
      const closed = i < parts.length - 1;   // 后面还有 ``` 才算写完
      if (!closed) {
        // 还没收尾：先当普通文本显示，避免代码块边打边跳
        appendPlain(frag, "```" + seg);
        return;
      }
      // 第一行通常是语言标识（python / js …），不显示
      const body = seg.replace(/^[a-zA-Z0-9_+#-]*\r?\n/, "");
      const code = document.createElement("code");
      code.className = "codeblock";
      code.textContent = body.replace(/\n$/, "");
      if (!streaming) {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "code-copy";
        btn.textContent = "复制";
        btn.addEventListener("click", () => {
          const done = () => {
            btn.textContent = "已复制";
            setTimeout(() => (btn.textContent = "复制"), 1200);
          };
          if (navigator.clipboard && navigator.clipboard.writeText) {
            navigator.clipboard.writeText(code.textContent).then(done, done);
          } else {
            done();
          }
        });
        code.appendChild(btn);
      }
      frag.appendChild(code);
    });
    if (streaming) {
      const caret = document.createElement("span");
      caret.className = "caret";
      caret.textContent = "▍";
      frag.appendChild(caret);
    }
    pEl.replaceChildren(frag);
  }

  /* 打字机：把流式送来的字先排队，再按固定节奏往气泡里放。
     为什么需要它：模型的 chunk 大小不固定，一次可能送来一整句。
     直接 textContent += t 会「唰」地整段出现——那才是"看着不像流式"的真正原因，
     跟后端是不是流式没关系。这里把节奏控制权拿回前端：
     积压越多放得越快，既明显又不拖沓（40 字/秒左右，接近人说话的观感）。
     render 回调：每输出一批就重新渲染整段（含代码块），而不是简单 += 纯文本。 */
  function makeTypewriter(pEl, scrollEl, render) {
    const q = [];          // 待显示的字符队列（按码点拆，避免把 emoji 拆坏）
    let timer = null;
    let drained = null;    // 队列排空后要执行的回调（收尾等待用）
    let shown = "";        // 已经显示出去的文本

    // 节奏：常态约 30~75 字/秒（明显能看见一个字一个字往外冒），
    // 只有积压特别多时才加速，免得长回复要等半天
    const tickMs = (n) => (n < 40 ? 32 : n < 120 ? 26 : n < 300 ? 20 : 14);
    const perTick = (n) => (n < 40 ? 1 : n < 120 ? 2 : n < 300 ? 3 : 6);

    const step = () => {
      if (!q.length) {
        timer = null;
        if (drained) { const f = drained; drained = null; f(); }
        return;
      }
      shown += q.splice(0, perTick(q.length)).join("");
      if (render) render(shown, true);
      else pEl.textContent = shown;
      if (scrollEl) scrollEl.scrollTop = scrollEl.scrollHeight;
      timer = setTimeout(step, tickMs(q.length));
    };

    return {
      text() { return shown; },
      push(text) {
        if (!text) return;
        q.push(...Array.from(text));
        if (!timer) timer = setTimeout(step, 0);
      },
      /* 队列排空后再 resolve：done 帧到了也要等字打完，否则会瞬间补全、前功尽弃 */
      flush() {
        return new Promise((resolve) => {
          if (!q.length && !timer) return resolve();
          drained = resolve;
        });
      },
      /* 出错/兜底时立即放完，别让半截文字卡住 */
      finishNow() {
        q.length = 0;
        if (timer) { clearTimeout(timer); timer = null; }
        if (drained) { const f = drained; drained = null; f(); }
      },
    };
  }

  function sendFree() {
    const text = el.identityInput.value.trim();
    if (!text) return;
    el.identityInput.value = "";
    // 检测前：这段对话只用于了解用户，不进入报告问答
    if (appEl && appEl.getAttribute("data-phase") === "intake") {
      pushMsg("user", text);
      sendIntake(text);
      return;
    }
    pushMsg("user", text);
    const p = pushMsg("agent", "思考中", true);
    if (!ONLINE) {
      setTimeout(() => {
        p.classList.remove("typing");
        p.textContent = agentReply(text);
        el.chatLog.scrollTop = el.chatLog.scrollHeight;
      }, 600 + Math.random() * 800);
      return;
    }
    chatHistory.push({ role: "user", content: text });
    const attachments = pendingFiles.map((f) => ({ filename: f.filename, content: f.isText ? f.content : "[二进制文件]", isText: f.isText }));
    pendingFiles = []; renderFileList();
    const payload = {
      message: text, report_id: lastReportId || "", history: chatHistory,
      page_state: { sample: currentSample || "cocoon", analyzed: analyzed },
      attachments,
    };

    // 工具调用的痕迹挂在气泡下方（一句话说清「刚才查了什么」），不打断正文
    let toolBox = null;
    const onTool = (d) => {
      if (!toolBox) {
        toolBox = document.createElement("div");
        toolBox.className = "ai-tools";
        (p.parentElement || p).appendChild(toolBox);
      }
      const chip = document.createElement("span");
      chip.className = "ai-tool" + (d.ok ? "" : " fail");
      const secs = d.duration_ms ? (d.duration_ms / 1000).toFixed(1) + "s" : "";
      chip.textContent = (d.ok ? "✓ " : "✕ ") + (d.display || d.name) + (secs ? " · " + secs : "");
      chip.title = d.summary || "";
      toolBox.appendChild(chip);
      el.chatLog.scrollTop = el.chatLog.scrollHeight;
    };

    const tw = makeTypewriter(p, el.chatLog, (t, streaming) => renderRich(p, t, streaming));
    chatStream(payload, (t) => {
      if (p.classList.contains("typing")) {
        p.classList.remove("typing");
        p.classList.add("streaming");
        p.textContent = "";
      }
      tw.push(t);
    }, onTool)
      .then(async (data) => {
        await tw.flush();                 // 字打完再定稿，否则 done 一到就瞬间补全
        p.classList.remove("typing", "streaming");
        let reply = data.reply || "（无回复）";
        renderRich(p, reply, false);

        // 危险操作：AI 要覆盖已有文件时，先问用户
        if (data.need_confirm) {
          const ok = await askConfirm(data.need_confirm.message,
            { title: "覆盖文件确认", yes: "覆盖", no: "保留原文件" });
          try {
            const r2 = await fetch(API + "/api/chat/confirm", {
              method: "POST", headers: { "Content-Type": "application/json" },
              body: JSON.stringify({ id: data.need_confirm.id, allow: ok }),
            });
            const d2 = await r2.json();
            reply = d2.reply || (ok ? "已覆盖。" : "已取消。");
            if (d2.files) data.files = d2.files;
          } catch (e) {
            reply = "确认请求发送失败：" + e;
          }
          renderRich(p, reply, false);
        }

        if (data.files && data.files.length > 0) {
          const fd = document.createElement("div");
          fd.style.cssText = "margin-top:8px;display:flex;flex-wrap:wrap;gap:8px";
          for (const f of data.files) {
            const a = document.createElement("a");
            a.href = (ONLINE ? API : "") + f.url + "?download=1";
            a.textContent = "📄 " + f.filename;
            a.setAttribute("download", f.filename);
            a.style.cssText = "display:inline-block;padding:4px 12px;background:#e8f4f8;border-radius:6px;color:#1a73e8;text-decoration:none;font-size:13px;cursor:pointer";
            fd.appendChild(a);
          }
          p.appendChild(fd);
          const last = data.files[data.files.length - 1];
          // 只有 HTML 才适合内嵌预览；Word/Excel 只能下载
          if (/\.html?$/i.test(last.filename)) {
            el.reportArea.innerHTML = `<iframe class="report-iframe" src="${ONLINE ? API : ""}/api/artifact/${last.filename}"></iframe>`;
          }
        }
        chatHistory.push({ role: "assistant", content: reply });
        el.chatLog.scrollTop = el.chatLog.scrollHeight;
      })
      .catch((e) => {
        tw.finishNow();
        p.classList.remove("typing", "streaming");
        p.textContent = "对话暂时连不上（" + (e && e.message ? e.message : e) + "），稍后再试一次。";
        el.chatLog.scrollTop = el.chatLog.scrollHeight;
      });
  }

  function pct(v) { return Math.round(v * 100) + "%"; }
  function agentReply(raw) {
    const s = SAMPLES[currentSample || "cocoon"], m = s.metrics, t = raw.trim();
    const has = (...res) => res.some((r) => r.test(t));
    let reply = "";
    if (has(/指标|雷达|五维|得分/)) {
      const dims = healthValues(s).sort((a, b) => a[1] - b[1]);
      reply = `五维里「${dims[0][0]}」(${pct(dims[0][1])}) 是最短板，最强是「${dims[dims.length-1][0]}」(${pct(dims[dims.length-1][1])})。判定「${s.verdict.grade}」。`;
    } else if (has(/方案|破壁|怎么改|行动/)) {
      reply = `报告给了 ${s.plan.length} 条动作，性价比最高：「${s.plan[0]}」`;
    } else if (has(/心理|画像|本质/)) {
      reply = s.verdict.tone === "good" ? "你的观看是主动选择，收藏与学习互相印证，属健康循环。" : "你处在「收藏安慰」回路——收藏替代了真实学习，越收藏越焦虑。";
    } else if (has(/数据|样本|分布/)) {
      reply = `本次 ${s.label}，${s.records} 条。品类：${Object.entries(s.category_dist).map(d => d[0] + " " + pct(d[1])).join("、")}。`;
    } else {
      reply = `关于「${t.slice(0, 18)}」，建议从短板入手：${s.plan[0]}`;
    }
    const prev = (has(/刚刚|上面|之前/) && talkMemory.lastTopic) ? `\n（接上次「${talkMemory.lastTopic}」）` : "";
    talkMemory.lastTopic = t.slice(0, 14); talkMemory.lastReply = reply.slice(0, 36);
    return reply + prev;
  }

  /* ================= 启动 ================= */
  const _q = new URLSearchParams(location.search);
  // 调试用：?phase=running / ?phase=done 可直接预览对应布局
  const _ph = _q.get("phase");
  setPhase(["intake", "running", "done"].includes(_ph) ? _ph : "intake");
  updateStartState();
  // 首屏就把用户拉进对话：先聊现状，再聊目标
  pushMsg("agent", INTAKE.greeting);
  renderQuick();
  el.identityInput.focus();

  /* ================= 新手引导（使用说明） =================
     第一次进来的人不知道「数据从哪来、三栏各看什么、报告怎么读」，
     所以做成一次性的分步说明：讲清三步操作 + 界面分区，关掉后不再自动弹，
     随时可以从右上角「? 使用说明」重新打开。
     没做成"贴一屏长文"：那种没人读；也没做成悬浮气泡引导：三栏都能拖拽，
     气泡对准的元素一动就跑偏。 */
  const GUIDE_KEY = "mw_guide_seen";
  const GUIDE_STEPS = [
    {
      icon: "🎯",
      title: "它是干什么的",
      key: "看清<b>你每天在被什么内容喂</b>，然后告诉你怎么破。",
      points: [
        "读你的 B站 / 抖音观看记录",
        "出一份 HTML 报告：看什么 · 几点看 · 重复多少",
        "附一份破壁清单：接下来该看点别的什么",
      ],
    },
    {
      icon: "⚡",
      title: "三步就出报告",
      key: "<b>选数据源 → 点开始检测 → 看右栏报告</b>",
      points: [
        "左栏选一个数据源",
        "点「开始检测」（赶时间可点「跳过对话」）",
        "十几秒后，右栏出报告",
      ],
    },
    {
      icon: "📥",
      title: "数据从哪来",
      key: "点一下就行，<b>不用装插件，也不用自己导出文件</b>。",
      points: [
        "B站 / 抖音：点它 → 选范围 → 开始采集",
        "首次要在 <code>edge://inspect</code> 勾一次「允许远程调试」",
        "有导出文件就点「导入」；没数据就点「样例」先看效果",
      ],
    },
    {
      icon: "📊",
      title: "报告怎么看",
      key: "先看第一行：<b>这次分析的是哪段数据</b>（多少条、几天）。",
      points: [
        "五个数字：杂不杂 · 多不多 · 重不重复 · 几点刷 · 存不存",
        "再往下：品类分布、时段分布",
        "最有用的是破壁清单和 7 天建议",
        "还想问，直接在左栏问它",
      ],
    },
  ];

  let guideIdx = 0;
  const guideMask = $("guideMask");

  function guidePaint() {
    const st = GUIDE_STEPS[guideIdx];
    $("guideStepNo").textContent = (guideIdx + 1) + " / " + GUIDE_STEPS.length;
    $("guideBody").innerHTML =
      '<div class="guide-head">' +
        '<span class="guide-ico">' + st.icon + "</span>" +
        '<h3 class="guide-h">' + st.title + "</h3>" +
      "</div>" +
      (st.key ? '<p class="guide-key">' + st.key + "</p>" : "") +
      '<ul class="guide-list">' + st.points.map(function (t) { return "<li>" + t + "</li>"; }).join("") + "</ul>" +
      (st.tip ? '<p class="guide-tip">' + st.tip + "</p>" : "");
    $("guideBody").scrollTop = 0;
    $("guideDots").innerHTML = GUIDE_STEPS.map(function (_, i) {
      return '<i class="' + (i === guideIdx ? "on" : "") + '"></i>';
    }).join("");
    $("guidePrev").style.visibility = guideIdx === 0 ? "hidden" : "visible";
    $("guideNext").textContent = guideIdx === GUIDE_STEPS.length - 1 ? "开始使用" : "下一步";
  }

  function openGuide() {
    guideIdx = 0;
    guidePaint();
    guideMask.hidden = false;
    setTimeout(function () { try { $("guideNext").focus(); } catch (e) {} }, 40);
  }

  function closeGuide() {
    guideMask.hidden = true;
    // 关过一次就不再自动弹；想再看走右上角的入口
    try { localStorage.setItem(GUIDE_KEY, "1"); } catch (e) {}
  }

  if (guideMask) {
    $("guideOpen").addEventListener("click", openGuide);
    $("guideClose").addEventListener("click", closeGuide);
    $("guideSkip").addEventListener("click", closeGuide);   // 跳过 = 关掉并记住，不再自动弹
    $("guidePrev").addEventListener("click", function () {
      if (guideIdx > 0) { guideIdx--; guidePaint(); }
    });
    $("guideNext").addEventListener("click", function () {
      if (guideIdx < GUIDE_STEPS.length - 1) { guideIdx++; guidePaint(); }
      else closeGuide();
    });
    // 点遮罩关掉（和别处弹窗一致）
    guideMask.addEventListener("click", function (e) {
      if (e.target === guideMask) closeGuide();
    });
    document.addEventListener("keydown", function (e) {
      if (guideMask.hidden) return;
      if (e.key === "Escape") { closeGuide(); return; }
      if (e.key === "ArrowRight" && guideIdx < GUIDE_STEPS.length - 1) { guideIdx++; guidePaint(); }
      if (e.key === "ArrowLeft" && guideIdx > 0) { guideIdx--; guidePaint(); }
    });

    // ?guide=3 直接翻到第 3 页（投屏演示、截图用；不影响正常流程）
    const guideWant = parseInt(_q.get("guide") || "0", 10);
    if (guideWant >= 1 && guideWant <= GUIDE_STEPS.length) {
      setTimeout(function () { openGuide(); guideIdx = guideWant - 1; guidePaint(); }, 200);
    } else {
      // 首次进入自动展示（投屏/回看报告的链接不打扰）
      let guideSeen = null;
      try { guideSeen = localStorage.getItem(GUIDE_KEY); } catch (e) {}
      if (!guideSeen && _q.get("last") !== "1" && !_q.get("demo") && !_q.get("sample")) {
        setTimeout(openGuide, 500);
      }
    }
  }


  /* 刷新后回到上次那份报告。
     以前「当前报告」只存在内存变量里，一刷新右栏就是空白，看起来像报告丢了，
     答辩投屏时得当场去点下拉。这里从 localStorage 取回来，并确认文件还在。 */
  (async function restoreLastReport() {
    if (!ONLINE) return;
    // 默认**不**自动恢复：一进页面右栏就摆着一份旧报告，谁都会以为「我刚刚跑过一遍」，
    // 也和「报告出来就清场、按钮复位」的策略冲突（进去应该是一个干净的初始态）。
    // 要投屏对比、或者想接着看上那份，用 ?last=1 显式取回；平时也能从右栏的报告下拉里选。
    if (_q.get("last") !== "1") return;
    if (_q.get("demo") || _q.get("sample")) return;  // 这两条路径有自己的开场
    let rid = null;
    try { rid = localStorage.getItem("mw_last_report"); } catch (e) { return; }
    if (!rid) return;
    try {
      const d = await fetch(API + "/api/reports", { cache: "no-store" }).then((r) => r.json());
      const alive = (d.items || []).some((it) => it.rid === rid);
      if (!alive) {                       // 文件被清掉了，别留一个永远加载不出来的 iframe
        try { localStorage.removeItem("mw_last_report"); } catch (e) {}
        return;
      }
      showReport(rid);
      loadReportHistory(rid);
      setPhase("done");                   // 不置 done 的话右栏是隐藏的，恢复了也看不见
      el.statusText.textContent = "已恢复上次报告";
    } catch (e) { /* 拉不到就安静跳过，不影响正常检测 */ }
  })();

  // 自动发现：本机已有导出文件就直接拿来用，用户不用选文件、不用点按钮。
  // 只读扫描指定目录，导入过的按指纹记住，不会重复导入。
  if (!_q.get("sample") && !_q.get("demo")) {
    setTimeout(async () => {
      try {
        const d = await fetch(API + "/api/auto-discover", { method: "POST" })
          .then((r) => r.json());
        if (d && d.ok && d.auto) {
          applyImported(d, "自动发现「" + d.file + "」");
        }
      } catch (e) { /* 本机没数据或服务没起，静默跳过 */ }
    }, 1600);
  }
  // 调试/彩排用：?demo=1 直接跑一遍 MOCK 全流程
  if (_q.get("demo") === "1") {
    setTimeout(() => {
      currentSample = _q.get("sample") || "cocoon";
      dataReady = true;
      updateStartState();
      runMock();
    }, 400);
  }
})();