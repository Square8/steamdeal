"""
사이트 룩 — '고를 수 있게 만드는 화면'.

이 사이트가 답해야 하는 질문은 하나다: "지금 살 만한/해볼 만한 게임이 뭐냐".
그래서 데이터를 다 뿌리지 않고, 표지(이미지)·가격·이유를 크게 보여준다.

색 역할 분리 (지킬 것):
  --brand   = 브랜드/링크/데이터 시리즈. 파랑. 좋다/나쁘다 의미 없음
  --deal    = 상태색. '관측 최저가' 전용. 라임. 다른 데 재사용 안 함
  --warn    = 상태색. '곧 끝남/주의' 전용. 주황
상태색은 색만으로 뜻을 전하지 않도록 항상 글자(또는 아이콘+글자)와 함께 쓴다.
라이트/다크 3중 스코프(:root / prefers-color-scheme / [data-theme])를 모두 정의한다.
"""

FONTS = (
    '<link rel="preconnect" href="https://fonts.googleapis.com">'
    '<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>'
    '<link rel="stylesheet" href="https://fonts.googleapis.com/css2?'
    'family=Gothic+A1:wght@400;500;700;800&'
    'family=Inter:wght@400;500;600;700;800;900&display=swap">'
)

CSS = """
/* ---- 라이트(기본 정의) ---- */
:root{
  --bg:#f2f5fa; --surface:#ffffff; --surface-2:#f7f9fc; --raised:#e9eef6;
  --ink:#0b1220; --ink-2:#48546a; --ink-3:#66707f; --line:#dde4ef;
  --brand:#1b63c4; --brand-ink:#ffffff; --brand-soft:rgba(27,99,196,.10);
  --deal:#3f6212; --deal-mark:#4d7c0f; --deal-soft:rgba(101,163,13,.16);
  --warn:#9a3412; --warn-soft:rgba(234,88,12,.14);
  --amber:#b45309; --amber-soft:rgba(180,83,9,.14);
  --st-epic:#7c3aed; --st-epic-btn:#7c3aed; --st-epic-ink:#ffffff; --st-epic-soft:rgba(124,58,237,.16);
  --st-steam:#2563eb; --st-steam-btn:#1d4ed8; --st-steam-ink:#ffffff; --st-steam-soft:rgba(37,99,235,.16);
  --st-gog:#eab308; --st-gog-btn:#facc15; --st-gog-ink:#141002; --st-gog-soft:rgba(234,179,8,.20);
  --grid:#e6ebf3; --shadow:0 1px 2px rgba(11,18,32,.06),0 8px 24px rgba(11,18,32,.06);
}
/* ---- 다크(시스템 설정) ---- */
@media (prefers-color-scheme: dark){
  :root:not([data-theme="light"]){
    --bg:#0b1220; --surface:#151e2e; --surface-2:#1a2436; --raised:#222e44;
    --ink:#eef2f8; --ink-2:#a8b4c8; --ink-3:#8b98ae; --line:#243044;
    --brand:#4da3ff; --brand-ink:#06101f; --brand-soft:rgba(77,163,255,.16);
    --deal:#a3e635; --deal-mark:#a3e635; --deal-soft:rgba(163,230,53,.16);
    --warn:#fb923c; --warn-soft:rgba(251,146,60,.16);
    --amber:#fbbf24; --amber-soft:rgba(251,191,36,.18);
    --st-epic:#a855f7; --st-epic-btn:#7e22ce; --st-epic-ink:#ffffff; --st-epic-soft:rgba(168,85,247,.22);
    --st-steam:#3b82f6; --st-steam-btn:#2563eb; --st-steam-ink:#ffffff; --st-steam-soft:rgba(59,130,246,.22);
    --st-gog:#facc15; --st-gog-btn:#facc15; --st-gog-ink:#141002; --st-gog-soft:rgba(250,204,21,.20);
    --grid:#1e2939; --shadow:0 1px 2px rgba(0,0,0,.4),0 10px 30px rgba(0,0,0,.35);
  }
}
/* ---- 다크(직접 지정) ---- */
:root[data-theme="dark"]{
  --bg:#0b1220; --surface:#151e2e; --surface-2:#1a2436; --raised:#222e44;
  --ink:#eef2f8; --ink-2:#a8b4c8; --ink-3:#8b98ae; --line:#243044;
  --brand:#4da3ff; --brand-ink:#06101f; --brand-soft:rgba(77,163,255,.16);
  --deal:#a3e635; --deal-mark:#a3e635; --deal-soft:rgba(163,230,53,.16);
  --warn:#fb923c; --warn-soft:rgba(251,146,60,.16);
  --amber:#fbbf24; --amber-soft:rgba(251,191,36,.18);
  --st-epic:#a855f7; --st-epic-btn:#7e22ce; --st-epic-ink:#ffffff; --st-epic-soft:rgba(168,85,247,.22);
  --st-steam:#3b82f6; --st-steam-btn:#2563eb; --st-steam-ink:#ffffff; --st-steam-soft:rgba(59,130,246,.22);
  --st-gog:#facc15; --st-gog-btn:#facc15; --st-gog-ink:#141002; --st-gog-soft:rgba(250,204,21,.20);
  --grid:#1e2939; --shadow:0 1px 2px rgba(0,0,0,.4),0 10px 30px rgba(0,0,0,.35);
}

*{box-sizing:border-box}
/* hidden 속성이 실제로 먹게 한다.
   .card 는 display:flex 라서, 작성자 규칙이 UA 의 [hidden]{display:none} 을 이겨버린다.
   이 한 줄이 없으면 검색·필터가 아무것도 숨기지 못한다(눈으로 확인한 실제 버그). */
[hidden]{display:none !important}
html{-webkit-text-size-adjust:100%; scroll-behavior:smooth}
body{
  margin:0; background:var(--bg); color:var(--ink);
  font-family:"Gothic A1","Inter","Apple SD Gothic Neo","Malgun Gothic",sans-serif;
  font-size:15px; line-height:1.55;
}
a{color:inherit; text-decoration:none}
/* 한국어는 어절 중간에서 줄이 바뀌면 읽기가 나빠진다("데모/를"). 제목류에 keep-all. */
h1,h2,h3,.lead h1,.hero-body h2,.dhero h1,.card-b .name,.sec-head h2{word-break:keep-all}
img{max-width:100%}
.wrap{max-width:1180px; margin:0 auto; padding:0 18px 72px}

/* 숫자는 Inter 등폭 숫자로 — 가격이 줄줄이 흔들리지 않게 */
.num,.price,.big,.strike,.pct,.updated,.tile .v,td,.hsearch input{
  font-family:"Inter",ui-sans-serif,system-ui,sans-serif;
  font-variant-numeric:tabular-nums;
}

/* ================= 헤더 ================= */
header.top{
  position:sticky; top:0; z-index:20;
  background:color-mix(in srgb, var(--bg) 88%, transparent);
  backdrop-filter:saturate(160%) blur(10px);
  border-bottom:1px solid var(--line);
}
.topin{
  max-width:1180px; margin:0 auto; padding:12px 18px;
  display:flex; align-items:center; gap:16px; flex-wrap:wrap;
}
.logo{display:flex; align-items:baseline; gap:9px; margin-right:auto}
.logo b{
  font-family:"Inter",sans-serif; font-weight:900; font-size:1.18rem;
  letter-spacing:-.035em;
}
.logo b i{color:var(--brand); font-style:normal}
.logo span{color:var(--ink-3); font-size:12px}
.freshness{
  display:flex; align-items:center; gap:6px; white-space:nowrap;
  color:var(--ink-2); font-family:"Inter",sans-serif; font-size:11.5px; font-weight:700;
}
.freshness time{color:var(--ink-3); font-weight:500}
.freshness.f-late{color:var(--amber)}
.freshness.f-stale,.freshness.f-needs{color:var(--warn)}
.freshness.f-late .live-dot{background:var(--amber); box-shadow:0 0 0 4px var(--amber-soft)}
.freshness.f-stale .live-dot,.freshness.f-needs .live-dot{background:var(--warn); box-shadow:0 0 0 4px var(--warn-soft)}
.live-dot{
  width:7px; height:7px; border-radius:50%; flex:none; background:var(--deal);
  box-shadow:0 0 0 4px var(--deal-soft);
}
/* 메뉴는 항상 둘째 줄. 웹폰트가 늦게 적용되며 첫 줄에서 밀려 내려가면 화면 전체가 밀린다(CLS). */
nav.jump{display:flex; gap:2px; flex-wrap:wrap; flex-basis:100%}
nav.jump a{
  padding:6px 11px; border-radius:8px; font-size:13px; font-weight:500;
  color:var(--ink-2);
}
nav.jump a:hover{background:var(--raised); color:var(--ink)}
nav.jump a:focus-visible{outline:2px solid var(--brand); outline-offset:1px}
nav.jump a.util{margin-left:10px; border-left:1px solid var(--line); border-radius:0 8px 8px 0}
.updated{color:var(--ink-3); font-size:11.5px}

/* 헤더 검색: 처음 온 사람이 검색 기능의 존재를 알 수 있어야 한다.
   맨 아래에 있으면 아무도 못 찾는다. */
.hsearch{display:flex; align-items:center; gap:0; position:relative}
.hsearch input{
  width:190px; padding:7px 32px 7px 12px; border-radius:9px; font-size:13px;
  background:var(--surface); color:var(--ink); border:1px solid var(--line);
  font-family:inherit;
}
.hsearch input::placeholder{color:var(--ink-3)}
.hsearch input:focus-visible{outline:2px solid var(--brand); outline-offset:1px}
.hsearch button{
  position:absolute; right:0; top:0; bottom:0; width:30px; display:grid;
  place-items:center; background:none; border:0; cursor:pointer; color:var(--ink-3);
  border-radius:0 9px 9px 0;
}
.hsearch button:hover{color:var(--brand)}
.hsearch button:focus-visible{outline:2px solid var(--brand); outline-offset:-2px}
.hsearch svg{width:14px; height:14px}

/* ================= 히어로: 오늘 하나 ================= */
.hero-sec{margin:26px 0 8px}
.eyebrow{
  display:flex; align-items:center; gap:8px; margin-bottom:10px;
  font-family:"Inter",sans-serif; font-size:11px; font-weight:700;
  letter-spacing:.14em; text-transform:uppercase; color:var(--ink-3);
}
.eyebrow::after{content:""; flex:1; height:1px; background:var(--line)}

/* 첫 화면 한 줄 명제 + 숫자.
   처음 온 사람은 2초 안에 '여기가 뭐 하는 곳인지' 알아야 한다.
   숫자는 빌드 때 실제 값으로 채운다 (문구는 오해가 없게 명제와 숫자를 분리). */
.lead{margin:30px 0 8px}
.lead h1{
  font-family:"Inter","Gothic A1",sans-serif; font-weight:800;
  font-size:clamp(1.6rem, 3.6vw, 2.4rem); letter-spacing:-.05em; line-height:1.16;
  margin:0 0 10px; text-wrap:balance;
}
.lead .facts{
  display:flex; flex-wrap:wrap; gap:8px 18px; margin:0;
  color:var(--ink-2); font-size:13.5px;
}
.lead .facts b{
  font-family:"Inter",sans-serif; font-variant-numeric:tabular-nums;
  color:var(--ink); font-weight:800;
}
.quick-actions{
  display:flex; gap:8px; flex-wrap:wrap; margin-top:18px;
}
.quick-actions a{
  display:inline-flex; align-items:center; min-height:38px; padding:0 14px;
  border:1px solid var(--line); border-radius:999px;
  background:var(--surface); color:var(--ink-2);
  font-size:13px; font-weight:700; white-space:nowrap;
}
.quick-actions a:hover{border-color:var(--brand); color:var(--ink); background:var(--brand-soft)}
.quick-actions a:focus-visible{outline:2px solid var(--brand); outline-offset:2px}

/* 홈 네 묶음(할인·인기·인디·데모·신작·기대작). 메뉴 이름과 같은 말을 묶음 머리에 쓴다.
   묶음 안 섹션은 간격을 좁혀서 한 덩어리로 보이게 한다. */
.group{margin-top:3.5rem}
.group > section{margin-top:2.25rem}
.group > .group-label + section{margin-top:0}
.group-label{
  display:flex; align-items:center; gap:10px; margin:0 0 14px;
  color:var(--brand); font-size:12.5px; font-weight:800; letter-spacing:.08em;
}
.group-label::after{content:""; flex:1; height:1px; background:var(--line)}
.hero{
  display:grid; grid-template-columns:minmax(0,1.25fr) minmax(0,1fr); gap:0;
  background:var(--surface); border:1px solid var(--line); border-radius:14px;
  overflow:hidden; box-shadow:var(--shadow);
}
.hero-img{position:relative; background:var(--raised); min-height:210px}
/* 이미지가 칸을 꽉 채우게. 안 그러면 본문이 더 길 때 아래에 빈 띠가 남는다. */
.hero-img .shot{height:100%}
.hero-img .shot img, .hero-img .ph{
  width:100%; height:100%; aspect-ratio:auto; object-fit:cover; display:block;
}
.hero-body{padding:22px 24px 20px; display:flex; flex-direction:column; gap:10px}
.hero-body h2{
  font-family:"Inter","Gothic A1",sans-serif; font-weight:800; font-size:1.55rem;
  margin:0; letter-spacing:-.03em; line-height:1.2; text-wrap:balance;
}
.hero-body .dev{color:var(--ink-3); font-size:12.5px; margin:-4px 0 0}
.hero-body .desc{color:var(--ink-2); font-size:13.5px; margin:0}
.whylist{list-style:none; margin:2px 0 0; padding:0; display:flex;
  flex-direction:column; gap:4px}
.whylist li{
  font-size:13px; color:var(--ink-2); padding-left:18px; position:relative;
}
.whylist li::before{
  content:"✓"; position:absolute; left:0; top:0;
  color:var(--deal); font-weight:700; font-size:12px;
}
.hero-price{display:flex; align-items:baseline; gap:10px; flex-wrap:wrap; margin-top:auto}
.hero-price .big{font-size:2.1rem; font-weight:800; letter-spacing:-.04em; line-height:1}
.buyrow{display:flex; gap:8px; flex-wrap:wrap; margin-top:12px}
.btn{
  display:inline-flex; align-items:center; gap:6px; padding:9px 15px;
  border-radius:9px; font-size:13.5px; font-weight:700; border:1px solid transparent;
  cursor:pointer; font-family:inherit; word-break:keep-all;
}
.btn-p{background:var(--brand); color:var(--brand-ink)}
.btn-p:hover{filter:brightness(1.08)}
.btn-s{background:transparent; color:var(--ink-2); border-color:var(--line)}
.btn-s:hover{border-color:var(--ink-3); color:var(--ink)}
.btn-s.wish-btn.on{color:#fb7185; border-color:rgba(251,113,133,.55); background:rgba(251,113,133,.10)}
.btn:focus-visible{outline:2px solid var(--brand); outline-offset:2px}

/* ================= 프리셋 필터 ================= */
.presets{display:flex; gap:7px; flex-wrap:wrap; margin:14px 0 4px}
.chip{
  padding:7px 13px; border-radius:999px; cursor:pointer;
  font-family:"Inter","Gothic A1",sans-serif; font-size:12.5px; font-weight:600;
  background:var(--surface); color:var(--ink-2); border:1px solid var(--line);
}
.chip:hover{color:var(--ink); border-color:var(--ink-3)}
.chip[aria-pressed="true"]{
  background:var(--brand); border-color:var(--brand); color:var(--brand-ink);
}
.chip:focus-visible{outline:2px solid var(--brand); outline-offset:2px}
.chip.reset-btn{background:transparent; border-style:dashed; color:var(--ink-3)}
.chip.reset-btn:hover{background:var(--surface-2); color:var(--ink)}

/* ================= 섹션 / 그리드 ================= */
/* 제목만 키우면 구획이 안 느껴진다. 섹션 사이 여백을 같이 넓힌다. */
html { scroll-padding-top: calc(var(--header-height, 60px) + 16px); }
section{margin-top:4rem}
.sec-head{display:flex; align-items:baseline; gap:10px; flex-wrap:wrap; margin-bottom:6px}
.sec-head h1,.sec-head h2{
  font-family:"Inter","Gothic A1",sans-serif; font-weight:800;
  font-size:clamp(1.3rem, 2vw, 1.5rem);
  margin:0; letter-spacing:-.03em;
}
.sec-head .cnt{
  font-family:"Inter",sans-serif; font-size:12px; font-weight:700; color:var(--ink-3);
}
.sec-head .more{margin-left:auto; font-size:12.5px; color:var(--brand); font-weight:600}
.sec-note{margin:2px 0 16px; color:var(--ink-3); font-size:13px; word-break:keep-all}
.lead .sub,.dhero .sub,.my-empty{word-break:keep-all}

.grid{display:grid; grid-template-columns:repeat(auto-fill,minmax(250px,1fr)); gap:14px}
/* 보조 섹션. 데스크톱에서는 그냥 그리드다 —
   가로 스크롤은 마우스 휠로 움직이지 않아서 잘린 카드가 그대로 안 보인 채 끝난다.
   손가락으로 밀 수 있는 좁은 화면에서만 레일이 된다. */
.rail{display:grid; grid-template-columns:repeat(auto-fill,minmax(250px,1fr)); gap:14px}

/* ================= 카드 ================= */
.card{
  position:relative; display:flex; flex-direction:column;
  background:var(--surface); border:1px solid var(--line); border-radius:12px;
  overflow:hidden; transition:transform .13s, border-color .13s, box-shadow .13s;
}
.card:hover{transform:translateY(-2px); border-color:var(--ink-3); box-shadow:var(--shadow)}
/* 눈이 멈출 곳을 하나 만든다. 모든 섹션에 쓰면 다시 균일해져서 의미가 없다. */
.card.big{grid-column:span 2; grid-row:span 1}
.card.big .name{font-size:19px}
.card.big .shot img, .card.big .ph{aspect-ratio:920/215}
@media (max-width:700px){ .card.big{grid-column:span 1}
  .card.big .name{font-size:15.5px}
  .card.big .shot img, .card.big .ph{aspect-ratio:460/215} }
.card:focus-visible{outline:2px solid var(--brand); outline-offset:2px}
.shot{position:relative; background:var(--raised)}
.shot img{width:100%; aspect-ratio:460/215; object-fit:cover; display:block}
/* 이미지가 없을 때: 검은 빈칸 대신 제목 머리글자를 쓴 자리표시 */
.ph{
  aspect-ratio:460/215; display:grid; place-items:center;
  background:linear-gradient(140deg,var(--raised),var(--surface-2));
  font-family:"Inter",sans-serif; font-weight:900; font-size:1.5rem;
  color:var(--ink-3); letter-spacing:-.04em;
}
.ribbon{
  position:absolute; top:8px; left:8px; padding:3px 8px; border-radius:7px;
  background:var(--brand); color:var(--brand-ink);
  font-family:"Inter",sans-serif; font-weight:800; font-size:12.5px;
  letter-spacing:-.02em;
}
.player-badge{
  position:absolute; top:8px; right:8px; max-width:calc(100% - 16px);
  padding:3px 7px; border-radius:7px; background:rgba(4,10,20,.78); color:#f3f7ff;
  backdrop-filter:blur(5px); font-family:"Inter",sans-serif; font-size:10.5px;
  font-weight:700; white-space:nowrap; overflow:hidden; text-overflow:ellipsis;
  display:inline-flex; align-items:center; gap:4px;
}
.player-badge::before{
  content:"●"; color:var(--deal); font-size:9px; line-height:1;
  animation:playerPulse 2s ease-in-out infinite;
}
@keyframes playerPulse{
  0%,100%{opacity:1; transform:scale(1)}
  50%{opacity:.35; transform:scale(.82)}
}
.ribbon + .player-badge{max-width:calc(100% - 78px)}
.wish{
  position:absolute; top:44px; right:8px; z-index:3; width:30px; height:30px;
  display:grid; place-items:center; padding:0; border:1px solid rgba(255,255,255,.22);
  border-radius:50%; background:rgba(4,10,20,.72); color:#f3f7ff;
  backdrop-filter:blur(5px); cursor:pointer; font-family:Arial,sans-serif;
  font-size:21px; line-height:1; transition:transform .13s, background .13s, color .13s;
}
.wish:hover{transform:scale(1.08); background:var(--brand); color:#fff}
.wish.on{background:var(--warn); border-color:var(--warn); color:#fff}
.wish:focus-visible{outline:2px solid var(--brand); outline-offset:2px}
.card.target-hit{border-color:var(--deal)}
.t.target-hit-tag{background:var(--deal-soft); border-color:var(--deal); color:var(--deal)}
.card-b{padding:11px 13px 13px; display:flex; flex-direction:column; gap:7px; flex:1}
.card-b .name{
  font-weight:800; font-size:15.5px; line-height:1.3; letter-spacing:-.02em;
  display:-webkit-box; -webkit-line-clamp:2; -webkit-box-orient:vertical;
  overflow:hidden; word-break:break-word; overflow-wrap:anywhere;
  min-height:40px;
}
.chips{display:flex; gap:4px; flex-wrap:wrap; min-height:22px}
/* 리뷰수·개발사는 3순위다. 제목과 같은 무게로 두면 스캔이 느려진다. */
.tagline{
  color:var(--ink-3); font-size:11px; overflow:hidden; text-overflow:ellipsis;
  white-space:nowrap; opacity:.85;
}
.price-note{
  white-space:normal; overflow:visible; text-overflow:clip;
  line-height:1.5; opacity:1; overflow-wrap:anywhere;
}
.card-f{
  margin-top:auto; padding-top:9px; border-top:1px solid var(--line);
  display:flex; align-items:flex-end; justify-content:space-between; gap:8px;
  flex-wrap:wrap;
}
.price{text-align:right; white-space:nowrap; margin-left:auto}
.price .now{font-size:15px; font-weight:800; letter-spacing:-.03em; display:block}
.price .strike{
  color:var(--ink-3); font-size:11.5px; text-decoration:line-through; display:block;
}
.pct{color:var(--brand); font-weight:800; font-size:13px}

.spark{width:52px; height:22px; display:block; flex:none}

/* 할인율은 '세기'가 한눈에 보여야 한다. 전부 같은 파랑이면 -90% 와 -25% 가 똑같아 보인다.
   색만으로 전하지 않도록 숫자를 항상 같이 쓰고, 75% 이상만 굵게 키운다. */
.offtag{font-family:"Inter",sans-serif; font-size:12.5px; font-weight:800}
.off-lo{color:var(--ink-3)}                      /* 49% 이하 — 흔하다 */
.off-mid{color:var(--brand)}                     /* 50~74% */
.off-hi{color:var(--amber); font-size:13.5px}    /* 75% 이상 — 드물다 */
.off-free{color:var(--deal)}                     /* 무료 배포 */
/* 글자색은 테마별 대비를 맞춘 --brand-ink 를 쓴다 (고정 색이면 한쪽에서 미달) */
.ribbon.r-hi{background:var(--amber); color:var(--brand-ink)}
.ribbon.r-lo{background:var(--raised); color:var(--ink-2)}

/* 할인이 없으면 구분선도 취소선도 없앤다. 다만 가격은 바닥에 정렬해서
   정보가 적은 카드도 높이와 가격 위치가 어긋나지 않게 한다. */
.card-f.bare{border-top:0; padding-top:0}

/* ================= 상태 칩 (글자 필수) ================= */
.t{
  display:inline-block; padding:2.5px 7px; border-radius:6px;
  font-family:"Inter","Gothic A1",sans-serif; font-size:11.5px; font-weight:800;
  letter-spacing:.01em; white-space:nowrap;
  background:var(--raised); color:var(--ink-2);
}
.t.demo{background:var(--brand-soft); color:var(--brand)}
/* 출시예정은 경고가 아니라 상태다. 주황은 할인 강도 전용으로 비워둔다. */
.t.soon{background:var(--raised); color:var(--ink-2)}
.t.new{background:var(--deal-soft); color:var(--deal)}
.t.free{background:var(--deal-soft); color:var(--deal)}
.t.atl{background:var(--deal-soft); color:var(--deal)}
.t.review{background:var(--brand-soft); color:var(--brand)}
.t.nokr,.t.adult{background:var(--raised); color:var(--ink-2)}
.badge{
  display:inline-flex; align-items:center; gap:3px; padding:1.5px 6px;
  border-radius:6px; background:var(--deal-soft); color:var(--deal);
  font-family:"Inter",sans-serif; font-size:11.5px; font-weight:800;
  white-space:nowrap;
}
.badge svg{width:9px; height:9px; flex:none}

/* ================= 탐색기 ================= */
.tools{
  display:flex; gap:8px; flex-wrap:wrap; align-items:center; margin:12px 0 14px;
}
.tools input[type=search]{
  flex:1 1 220px; min-width:160px; padding:9px 13px; border-radius:9px;
  font-family:inherit; font-size:14px;
  background:var(--surface); color:var(--ink); border:1px solid var(--line);
}
.tools input[type=search]:focus-visible{outline:2px solid var(--brand); outline-offset:1px}
.tools select{
  padding:9px 11px; border-radius:9px; font-family:inherit; font-size:13px;
  background:var(--surface); color:var(--ink); border:1px solid var(--line);
}
.deal-filters{display:flex; flex-wrap:wrap; gap:8px 14px}
.deal-filters .sw{min-height:36px; cursor:pointer}
.sw{
  display:inline-flex; align-items:center; gap:7px; font-size:12.5px;
  color:var(--ink-2); cursor:pointer; user-select:none;
}
.sw input{accent-color:var(--brand); width:15px; height:15px}
.none{
  grid-column:1/-1; padding:34px 16px; text-align:center;
  color:var(--ink-3); font-size:13.5px;
}
/* 전체 목록은 처음에 일부만 그린다. 120개를 한 번에 세로로 쌓으면
   모바일에서 2만 픽셀이 되고 아무도 끝까지 내려가지 않는다. */
.morewrap{display:flex; justify-content:center; margin-top:18px}
.morebtn{
  padding:10px 22px; border-radius:10px; cursor:pointer; font-family:inherit;
  font-size:13.5px; font-weight:700;
  background:var(--surface); color:var(--ink-2); border:1px solid var(--line);
}
.morebtn:hover{border-color:var(--ink-3); color:var(--ink)}
.morebtn:focus-visible{outline:2px solid var(--brand); outline-offset:2px}

/* ================= 통계 스트립 ================= */
.tiles{
  display:grid; grid-template-columns:repeat(auto-fit,minmax(110px,1fr));
  background:var(--surface); border:1px solid var(--line); border-radius:12px;
  overflow:hidden; margin-top:16px;
}
.tile{padding:11px 15px; border-right:1px solid var(--line)}
.tile:last-child{border-right:0}
.tile .k{
  font-family:"Inter",sans-serif; font-size:9.5px; letter-spacing:.14em;
  text-transform:uppercase; color:var(--ink-3); font-weight:700;
}
.tile .v{font-size:1.28rem; font-weight:800; letter-spacing:-.035em; margin-top:1px}
.tile .v small{font-size:.55em; font-weight:500; color:var(--ink-3); margin-left:2px}

footer{
  margin-top:46px; padding-top:16px; border-top:1px solid var(--line);
  color:var(--ink-3); font-size:11.5px; line-height:1.75;
}
footer p{margin:0}

/* ================= 상세: '이게 무슨 게임인가'에 답하는 부분 ================= */
.dmedia{border-radius:12px; overflow:hidden; border:1px solid var(--line);
  background:var(--surface); max-width:100%}
.dmedia .shot{border:0; border-radius:0}
.dmedia-stage{position:relative; aspect-ratio:16/9; background:#000; overflow:hidden}
.dvid{display:block; width:100%; height:100%; background:#000; object-fit:contain}
.dmedia-img{display:block; width:100%; height:100%; object-fit:cover; cursor:zoom-in; background:#000}
.dmedia-nav{
  position:absolute; top:50%; transform:translateY(-50%); z-index:2;
  width:34px; height:48px; border:0; border-radius:8px;
  background:rgba(11,18,32,.62); color:#fff; font-size:24px; line-height:1;
  display:flex; align-items:center; justify-content:center; cursor:pointer;
  opacity:.82; transition:opacity .15s, background .15s;
}
.dmedia-nav:hover{opacity:1; background:rgba(11,18,32,.86)}
.dmedia-nav.prev{left:8px}
.dmedia-nav.next{right:8px}
.dmedia-nav:focus-visible,.dmedia-zoom:focus-visible,.dthumb:focus-visible,
.dlbox-close:focus-visible,.dlbox-nav:focus-visible{outline:2px solid var(--brand); outline-offset:2px}
.dmedia-zoom{
  position:absolute; top:10px; right:10px; z-index:2;
  width:32px; height:32px; border:0; border-radius:8px;
  background:rgba(11,18,32,.68); color:#fff; font-size:15px; line-height:1;
  display:flex; align-items:center; justify-content:center; cursor:pointer;
}
.dmedia-zoom:hover{background:rgba(11,18,32,.9)}
.dmedia-thumbs{
  display:flex; gap:6px; padding:8px; background:var(--surface);
  border-top:1px solid var(--line); overflow-x:auto; scrollbar-width:none;
}
.dmedia-thumbs::-webkit-scrollbar{display:none}
.dthumb{
  position:relative; flex:0 0 calc((100% - 24px) / 5); min-width:74px; aspect-ratio:16/9;
  padding:0; border:2px solid transparent; border-radius:7px; overflow:hidden;
  background:var(--raised); cursor:pointer; opacity:.68;
  transition:opacity .15s, border-color .15s;
}
.dthumb:hover{opacity:.95}
.dthumb.is-active{opacity:1; border-color:var(--brand)}
.dthumb img{display:block; width:100%; height:100%; object-fit:cover}
.dthumb-play{
  position:absolute; inset:0; margin:auto; width:26px; height:26px; border-radius:999px;
  background:rgba(11,18,32,.78); color:#fff; font-size:11px; padding-left:2px;
  display:flex; align-items:center; justify-content:center; pointer-events:none;
  box-shadow:0 1px 4px rgba(0,0,0,.4);
}
.dthumb-ph{display:flex; width:100%; height:100%; align-items:center; justify-content:center; color:var(--ink-2); font-size:14px}
dialog.dmedia-lightbox{
  margin:auto; padding:0; border:0; background:transparent; max-width:min(94vw,1280px); max-height:92vh;
  overflow:visible; color:#fff;
}
dialog.dmedia-lightbox::backdrop{background:rgba(6,10,18,.84); backdrop-filter:blur(3px)}
.dlbox-inner{position:relative; display:flex; align-items:center; justify-content:center}
.dlbox-img{display:block; max-width:92vw; max-height:84vh; width:auto; height:auto; border-radius:10px; background:#000; box-shadow:0 18px 48px rgba(0,0,0,.6)}
.dlbox-close{
  position:absolute; top:-42px; right:0; width:34px; height:34px; border:0; border-radius:999px;
  background:rgba(255,255,255,.16); color:#fff; font-size:16px; cursor:pointer;
}
.dlbox-close:hover{background:rgba(255,255,255,.28)}
.dlbox-nav{
  position:absolute; top:50%; transform:translateY(-50%); width:42px; height:58px; border:0; border-radius:10px;
  background:rgba(11,18,32,.68); color:#fff; font-size:28px; cursor:pointer;
}
.dlbox-nav:hover{background:rgba(11,18,32,.9)}
.dlbox-nav.prev{left:10px}
.dlbox-nav.next{right:10px}
.dlbox-cap{
  position:absolute; bottom:-32px; left:50%; transform:translateX(-50%);
  font-size:13px; color:rgba(255,255,255,.85); font-weight:600; white-space:nowrap;
}

/* ================= 상세 ================= */
.back{display:inline-block; margin:20px 0 14px; color:var(--ink-3); font-size:13px}
.back:hover{color:var(--ink)}
.dhero{
  display:grid; grid-template-columns:minmax(0,520px) minmax(0,1fr); gap:24px;
  align-items:start;
}
@media (min-width:861px){
  .detail-hero .detail-buy-info{grid-area:1 / 2}
  .detail-hero .dmedia{grid-area:1 / 1}
}
.detail-buy-info .price-now{margin-top:8px}
.dhead{display:flex; align-items:center; gap:12px}
.dhead h1{min-width:0}
.dhead-title{min-width:0; overflow-wrap:anywhere}
.dhead-meta{margin:3px 0 0; color:var(--ink-2); font-size:13px}
.dhero-intro{margin:14px 0 0; font-size:18px; font-weight:700; line-height:1.45; overflow-wrap:anywhere}
.dhead-thumb{display:none}
.dhero .shot{border-radius:12px; overflow:hidden; border:1px solid var(--line)}
.dhero h1{
  font-family:"Inter","Gothic A1",sans-serif; font-weight:800; font-size:1.65rem;
  margin:0 0 4px; letter-spacing:-.035em; line-height:1.18; text-wrap:balance;
}
.dhero .desc{color:var(--ink-2); font-size:14px; margin:8px 0 0}
.price-now{display:flex; align-items:baseline; gap:11px; margin:16px 0 0; flex-wrap:wrap}
.price-now .big{font-size:2.15rem; font-weight:800; letter-spacing:-.045em}
.price-now .strike{color:var(--ink-3); text-decoration:line-through; font-size:14px}
.price-now .pct{font-size:15px}
.dhero-verdict{display:flex; flex-wrap:wrap; gap:6px; margin:10px 0 2px}
.dv-pill{
  display:inline-flex; align-items:center; gap:4px; padding:4px 9px; border-radius:7px;
  font-family:"Inter","Gothic A1",sans-serif; font-size:12px; font-weight:700;
  background:var(--surface-2); color:var(--ink-2); border:1px solid var(--line);
}
.dv-pill.dv-deal{background:var(--deal-soft); color:var(--deal); border-color:transparent}
.dv-pill.dv-brand{background:var(--brand-soft); color:var(--brand); border-color:transparent}

.panel{
  background:var(--surface); border:1px solid var(--line); border-radius:12px;
  padding:17px 18px 12px; margin-top:20px;
}
.panel h3{
  font-family:"Inter","Gothic A1",sans-serif; font-weight:800; font-size:.82rem;
  letter-spacing:.1em; text-transform:uppercase; margin:0 0 4px; color:var(--ink-2);
}
.panel .sub{margin:0 0 13px; color:var(--ink-3); font-size:12.5px}
.target-row{display:flex; align-items:center; gap:8px; flex-wrap:wrap}
.ts-list{display:grid; gap:8px; margin:0 0 12px}
.ts-row{display:flex; align-items:center; gap:10px; flex-wrap:wrap; padding:9px 11px;
  background:var(--surface-2); border:1px solid var(--line); border-radius:9px}
.ts-row .ts-k{color:var(--ink-2); font-size:13px}
.ts-row strong{margin-left:auto; font-size:14.5px}
.ts-row .target-suggest{padding:7px 11px}
.target-hint{margin:6px 0 0; color:var(--ink-2); font-size:13px; display:flex; flex-wrap:wrap; align-items:center; gap:4px 8px}
.target-hint strong{color:var(--ink)}
.ts-inline{appearance:none; border:1px solid var(--brand); background:transparent; color:var(--brand);
  border-radius:7px; padding:4px 9px; font:700 12.5px "Inter","Gothic A1",sans-serif; cursor:pointer}
.ts-inline[aria-pressed="true"]{background:var(--brand-soft); border-color:transparent}
.ts-inline:focus-visible{outline:2px solid var(--brand); outline-offset:1px}
.target-hint .ts-where{color:var(--ink-3); font-size:11.5px}
.target-input{
  flex:0 1 158px; min-width:0; padding:9px 10px; border-radius:9px;
  border:1px solid var(--line); background:var(--surface-2); color:var(--ink);
  font:700 14px "Inter","Gothic A1",sans-serif;
}
.target-input:focus-visible{outline:2px solid var(--brand); outline-offset:1px}
.target-row > span{color:var(--ink-2); font-size:13px}
.target-save{padding:9px 13px}
.target-del{padding:9px 13px}
.target-result{min-height:18px; margin:10px 0 0; color:var(--ink-3); font-size:12.5px; line-height:1.4}
.target-result.hit{color:var(--deal)}
.current-target{color:var(--ink); font-size:13.5px}
.chartwrap{position:relative}
.chart{display:block; width:100%; height:auto; touch-action:pan-y}
.tip{
  position:absolute; pointer-events:none; opacity:0; transition:opacity .09s;
  background:var(--raised); border:1px solid var(--line); border-radius:8px;
  padding:6px 9px; z-index:2; white-space:nowrap;
  font-family:"Inter",sans-serif; font-size:12px;
}
.tip.on{opacity:1}
.tip .d{color:var(--ink-3); font-size:10.5px}
.tip .p{font-weight:800}
.waiting{
  padding:26px 14px; text-align:center; color:var(--ink-3); font-size:13px;
  background:var(--surface-2); border-radius:9px; border:1px dashed var(--line);
}

table{width:100%; border-collapse:collapse; font-size:13px; margin-top:2px}
th{
  text-align:left; padding:8px 10px; border-bottom:1px solid var(--line);
  width:1%;                      /* 이름 열은 내용 폭까지만. 값이 멀어지면 읽기 흐름이 끊긴다 */
  font-family:"Inter",sans-serif; font-size:9.5px; letter-spacing:.13em;
  text-transform:uppercase; color:var(--ink-3); font-weight:700; white-space:nowrap;
}
td{padding:7px 10px; border-bottom:1px solid var(--line)}
tr:last-child td{border-bottom:0}
.tablewrap{overflow-x:auto}
details{margin-top:12px}
summary{cursor:pointer; color:var(--ink-3); padding:4px 0; font-size:12.5px}
summary:hover{color:var(--ink)}
summary:focus-visible{outline:2px solid var(--brand); outline-offset:2px}

/* ================= 반응형 ================= */
@media (max-width:860px){
  .hero{grid-template-columns:1fr}
  .hero-img{aspect-ratio:460/215; min-height:0}
  .dhero{grid-template-columns:1fr}
  .dhero .shot{max-width:420px}
  .dmedia{max-width:560px; width:100%}
}
@media (max-width:560px){
  .wrap{padding:0 13px 60px}
  .grid{grid-template-columns:repeat(auto-fill,minmax(158px,1fr)); gap:11px}
  .rail{
    grid-template-columns:none; grid-auto-flow:column; grid-auto-columns:204px;
    overflow-x:auto; padding-bottom:10px; scroll-snap-type:x proximity;
    scrollbar-width:none;
  }
  .rail::-webkit-scrollbar{display:none}
  .rail > *{scroll-snap-align:start}
  .rail .card-b{padding:10px 11px 11px; gap:6px}
  .rail .card-b .name{font-size:15px}
  .rail .tagline{font-size:10.5px}
  .tagline{white-space:normal; display:-webkit-box; -webkit-line-clamp:2; -webkit-box-orient:vertical; line-height:1.35; word-break:keep-all}
  .rail .shot img, .rail .ph{aspect-ratio:16/9}
  .rail .ribbon{padding:2px 6px; font-size:11px}
  .rail .player-badge{padding:2px 6px; font-size:10px}
  .rail .wish{top:79px; right:8px; width:28px; height:28px; font-size:18px}
  /* 휴대폰: 가격을 제목 바로 아래로 올려 첫 화면에서 보이게 한다(2026-11-30 개편안 3번).
     '8,800원 -80% 44,000원'을 한 줄에 모으고, 같은 할인율을 표지에 한 번 더 쓰지 않는다.
     짧은 제목도 두 줄 높이를 채우던 규칙은 풀어 빈 줄을 없앤다. */
  .card .card-b > *{order:2}
  .card .card-b > .name{order:0; min-height:0}
  .card .card-b > .card-f{order:1; margin-top:0; padding-top:0; border-top:0;
    justify-content:flex-start; align-items:baseline; gap:2px 7px}
  .card .card-f > .price{display:contents}
  .card .card-f .price .now{order:0; font-size:16px}
  .card .card-f > .offtag{order:1}
  .card .card-f .price .strike{order:2; display:inline}
  .card:has(.card-f .offtag[class*="off-"]) .ribbon{display:none}
  section{margin-top:3.25rem}
  .lead{margin-top:16px}
  .lead h1{font-size:1.5rem; margin-bottom:6px}
  .lead .facts{gap:6px 13px; font-size:12.5px}
  .quick-actions{margin-top:12px}
  .group{margin-top:2.75rem}
  .group > section{margin-top:2rem}
  /* 바로가기는 옆으로 밀어야 보이면 절반은 없는 셈이다. 줄을 바꿔 전부 보여준다. */
  .quick-actions{gap:6px}
  .quick-actions a{min-height:36px; padding:0 11px; font-size:12.5px}
  .hero-body{padding:17px 17px 16px}
  .hero-body h2{font-size:1.3rem}
  .hero-price .big{font-size:1.75rem}
  .buyrow .btn{flex:1; justify-content:center}
  .detail-buy-info .buyrow .btn-p{flex:1 0 100%}
  .detail-buy-info .buyrow:has([data-wish-list-name]) .btn-s{flex:auto; padding-inline:8px; white-space:nowrap}
  .dhead-thumb{display:block; flex:none; width:104px; height:auto; aspect-ratio:460/215;
    object-fit:cover; border-radius:8px; background:var(--raised)}
}
@media (max-width:700px){
  /* 모바일(700px 이하) 상단 nav: 한 줄 유지, 가로 스와이프, scrollbar 숨김, 충분한 탭 영역 */
  nav.jump{
    order:3; width:100%; max-width:100%; overflow-x:auto; -webkit-overflow-scrolling:touch;
    padding:2px 0 6px; flex-wrap:nowrap;
    scrollbar-width:none; -ms-overflow-style:none;
  }
  nav.jump::-webkit-scrollbar{display:none}
  nav.jump a{
    white-space:nowrap; flex:0 0 auto;
    padding:7px 11px; min-height:36px; display:inline-flex; align-items:center;
  }
  nav.jump a.util{margin-left:4px}
  .topin{padding:10px 13px; gap:10px; max-width:100%}
  .logo span{display:none}
  .logo{margin-right:0; flex:none}
  .freshness{margin-left:auto}
  .freshness.f-ok .f-time{display:none}
  .hsearch{order:2; flex:1 1 100%; min-width:0}
  .hsearch input{width:100%}
}
/* 700px 규칙보다 뒤에 둬야 이긴다.
   메뉴 7개가 390px 한 줄에 다 들어가게 — 옆으로 밀어야 보이는 메뉴는 없는 메뉴다. */
@media (max-width:560px){
  nav.jump{gap:0}
  nav.jump a{padding:7px 6px; font-size:12.5px}
}
@media (prefers-reduced-motion:reduce){
  *{transition:none !important; scroll-behavior:auto !important}
  .card:hover{transform:none}
  .player-badge::before{animation:none}
}
"""

BADGE_ATL = (
    '<span class="badge">'
    '<svg viewBox="0 0 10 10" aria-hidden="true" fill="currentColor">'
    '<path d="M5 9.5L.7 4h2.6V.5h3.4V4h2.6z"/></svg>관측 최저가</span>'
)

CSS += '''
/* Compare Table */
.compare-container { overflow-x: auto; -webkit-overflow-scrolling: touch; padding-bottom: 2rem; }
.compare-table { width: 100%; table-layout: fixed; border-collapse: collapse; text-align: center; }
.compare-table th, .compare-table td { padding: 1rem; border: 1px solid var(--line); }
.compare-table th { background: var(--surface); font-weight: bold; width: 18%; white-space: normal; word-break: keep-all; overflow-wrap: break-word; }
.compare-table td { vertical-align: top; background: var(--surface-2); word-break: keep-all; overflow-wrap: break-word; }
.compare-table img { max-width: 100%; border-radius: 4px; display: block; margin: 0 auto 0.5rem; }
.compare-table .del-btn { margin-top: 1rem; }
.empty-state { text-align: center; padding: 4rem 1rem; color: var(--ink-2); }
.scroll-hint { text-align: center; color: var(--ink-2); font-size: 13px; margin-bottom: 0.5rem; display: none; }
@media (max-width: 600px) {
  .compare-table th, .compare-table td { padding: 0.55rem; font-size: 13px; }
  .compare-table th { width: 25%; }
  .compare-three .compare-table { min-width: 480px; }
  .compare-three .scroll-hint { display: block; }
}

/* ================= 내 찜 목록 ================= */
.my-card {
  position: relative;
  display: flex;
  flex-direction: column;
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: 12px;
  overflow: hidden;
  transition: transform .13s, border-color .13s, box-shadow .13s;
}
.my-card:hover {
  transform: translateY(-2px);
  border-color: var(--ink-3);
  box-shadow: var(--shadow);
}
.my-card.target-hit {
  border-color: var(--deal);
}
.my-card-head {
  position: relative;
  background: var(--raised);
}
.my-card-head a {
  display: block;
}
.my-card-head img {
  width: 100%;
  aspect-ratio: 460/215;
  object-fit: cover;
  display: block;
}
.my-hit-badge {
  position: absolute;
  top: 8px;
  right: 8px;
  background: var(--deal);
  color: #fff;
  padding: 3px 8px;
  border-radius: 6px;
  font-size: 11px;
  font-weight: 800;
  box-shadow: 0 2px 4px rgba(0,0,0,0.2);
}
.my-card-body {
  padding: 12px;
  display: flex;
  flex-direction: column;
  gap: 8px;
  flex: 1;
}
.my-card-title {
  font-size: 15px;
  font-weight: 700;
  color: var(--ink);
  text-decoration: none;
  line-height: 1.3;
}
.my-card-title:hover {
  text-decoration: underline;
}
.my-price-row {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  margin-top: 2px;
}
.my-target-panel {
  margin-top: auto;
  padding: 8px 10px;
  background: var(--surface-2);
  border-radius: 8px;
  border: 1px solid var(--line);
  font-size: 12.5px;
}
.my-target-status {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 6px;
  flex-wrap: wrap;
}
.my-target-status.hit .target-hit-text {
  color: var(--deal);
  font-weight: 700;
}
.my-target-actions {
  display: flex;
  gap: 6px;
  margin-top: 6px;
}
.my-card-foot {
  display: flex;
  gap: 8px;
  padding: 0 12px 12px;
}
.my-card-foot .btn {
  flex: 1;
  text-align: center;
  justify-content: center;
}
@media (max-width: 600px) {
  .my-card-body { padding: 10px; }
  .my-card-foot { padding: 0 10px 10px; }
  .my-card-title { font-size: 14px; }
  .my-target-actions { flex-direction: column; }
}

/* ================= 가격 판단 요약 ================= */
.price-judge {
  margin: 12px 0 16px;
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.pj-banner {
  padding: 9px 12px;
  border-radius: 8px;
  font-size: 13.5px;
  line-height: 1.4;
  display: flex;
  justify-content: space-between;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px;
}
.pj-banner.pj-deal {
  background: var(--deal-soft);
  color: var(--deal);
  border: 1px solid var(--deal);
}
.pj-banner.pj-warn {
  background: var(--surface-2);
  color: var(--ink-2);
  border: 1px dashed var(--line);
}
.pj-banner.pj-info {
  background: var(--surface-2);
  color: var(--ink);
  border: 1px solid var(--line);
}
.pj-msg {
  font-weight: 600;
}
.pj-last {
  font-size: 12px;
  color: var(--ink-3);
  font-weight: 400;
}
.pj-tiles {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 8px;
}
.pj-tile {
  background: var(--surface-2);
  border: 1px solid var(--line);
  border-radius: 8px;
  padding: 9px 12px;
  display: flex;
  flex-direction: column;
  gap: 3px;
}
.pj-k {
  font-size: 11.5px;
  color: var(--ink-3);
  font-weight: 600;
}
.pj-v {
  font-size: 15px;
  font-weight: 800;
  color: var(--ink);
  font-family: "Inter", ui-sans-serif, system-ui, sans-serif;
  font-variant-numeric: tabular-nums;
}
.pj-v.pj-deal-text {
  color: var(--deal);
}
.pj-v.pj-up {
  color: var(--ink-2);
}
.pj-v.pj-muted {
  color: var(--ink-3);
  font-size: 13.5px;
  font-weight: 600;
}

@media (max-width: 600px) {
  .pj-tiles {
    grid-template-columns: repeat(2, 1fr);
  }
  .pj-banner {
    flex-direction: column;
    align-items: flex-start;
  }
}

/* ================= 검색 자동완성 ================= */
.hsearch {
  position: relative;
}
.ac-wrap {
  position: relative;
  flex: 1 1 220px;
  min-width: 160px;
  display: inline-flex;
}
.ac-wrap input[type=search] {
  width: 100%;
}
.ac-dropdown {
  position: absolute;
  top: calc(100% + 4px);
  left: 0;
  right: 0;
  z-index: 1000;
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: 10px;
  box-shadow: 0 4px 16px rgba(0,0,0,0.3);
  overflow: hidden;
  max-width: 100%;
  box-sizing: border-box;
}
.ac-item {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 8px 10px;
  text-decoration: none;
  color: var(--ink);
  border-bottom: 1px solid var(--line);
  transition: background .1s;
}
.ac-item:last-child {
  border-bottom: none;
}
.ac-item:hover, .ac-item.active {
  background: var(--raised);
}
.ac-thumb {
  width: 48px;
  height: 27px;
  flex: 0 0 48px;
  border-radius: 4px;
  overflow: hidden;
  background: var(--surface-2);
}
.ac-thumb img {
  width: 100%;
  height: 100%;
  object-fit: cover;
  display: block;
}
.ac-thumb .ph {
  width: 100%;
  height: 100%;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 10px;
  font-weight: 700;
  color: var(--ink-3);
}
.ac-info {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
  flex: 1;
}
.ac-name {
  font-size: 13px;
  font-weight: 600;
  color: var(--ink);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.ac-p-row {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 12px;
}
.ac-p-row .ribbon {
  position: static;
  padding: 1px 6px;
  font-size: 11px;
  border-radius: 5px;
  line-height: 1.3;
}
.ac-price {
  color: var(--ink-2);
  font-weight: 700;
  font-family: "Inter", ui-sans-serif, system-ui, sans-serif;
  font-variant-numeric: tabular-nums;
}
@media (max-width: 700px) {
  .ac-dropdown {
    width: 100%;
    left: 0;
    right: 0;
  }
}

/* ================= 운영 상태 (status.html) ================= */
.status-wrap { max-width: 960px; margin: 0 auto; padding: 10px 0 30px; }
.status-header { margin-bottom: 20px; }
.status-header h1 { font-size: 1.8rem; font-weight: 800; margin: 0 0 6px; letter-spacing: -.03em; }
.status-header p { color: var(--ink-2); font-size: 14px; margin: 0; }
.status-banner {
  display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 14px;
  background: var(--surface); border: 1px solid var(--line); border-radius: 12px;
  padding: 16px 20px; margin-bottom: 24px;
}
.status-banner-left { display: flex; align-items: center; gap: 12px; }
.status-indicator { display: inline-flex; align-items: center; gap: 8px; font-weight: 800; font-size: 1.1rem; }
.status-dot { width: 12px; height: 12px; border-radius: 50%; display: inline-block; }
.status-dot.st-ok { background: var(--good, #10b981); box-shadow: 0 0 8px rgba(16,185,129,0.4); }
.status-dot.st-late { background: #f59e0b; box-shadow: 0 0 8px rgba(245,158,11,0.4); }
.status-dot.st-stale { background: #ef4444; box-shadow: 0 0 8px rgba(239,68,68,0.4); }
.status-banner-right { color: var(--ink-3); font-size: 13px; }

.status-alerts { margin-bottom: 24px; display: flex; flex-direction: column; gap: 10px; }
.status-alert {
  padding: 13px 16px; border-radius: 10px; font-size: 13.5px; line-height: 1.5; border: 1px solid var(--line);
}
.status-alert.alert-ok { background: rgba(16,185,129,0.08); border-color: rgba(16,185,129,0.3); color: #10b981; }
.status-alert.alert-warn { background: rgba(245,158,11,0.08); border-color: rgba(245,158,11,0.3); color: #f59e0b; }
.status-alert.alert-error { background: rgba(239,68,68,0.08); border-color: rgba(239,68,68,0.3); color: #ef4444; }
.status-alert.alert-info { background: rgba(59,130,246,0.08); border-color: rgba(59,130,246,0.3); color: #60a5fa; }
.status-alert strong { font-weight: 700; margin-right: 6px; }

.status-grid {
  display: grid; grid-template-columns: repeat(auto-fit, minmax(176px, 1fr)); gap: 14px; margin-bottom: 28px;
}
.status-card {
  background: var(--surface); border: 1px solid var(--line); border-radius: 12px;
  padding: 16px; display: flex; flex-direction: column; justify-content: space-between;
}
.status-card .st-label { font-size: 12px; font-weight: 700; color: var(--ink-3); text-transform: uppercase; letter-spacing: .05em; word-break: keep-all; }
.status-card .st-val { font-size: 1.55rem; font-weight: 800; color: var(--ink); margin: 6px 0 2px; }
.status-card .st-sub { font-size: 12px; color: var(--ink-2); word-break: keep-all; }

.status-disclaimer {
  font-size: 12px; color: var(--ink-3); line-height: 1.6; padding: 14px 16px;
  background: var(--surface-2); border-radius: 8px; border: 1px solid var(--line);
}
.status-disclaimer p { margin: 0; }

@media (max-width: 700px) {
  .status-grid { grid-template-columns: repeat(2, 1fr); gap: 10px; }
  .status-card { padding: 12px; }
  .status-card .st-val { font-size: 1.25rem; }
}

/* ================= 404 Not Found ================= */
.err-page {
  text-align: center;
  padding: 80px 20px 100px;
  max-width: 520px;
  margin: 0 auto;
}
.err-code {
  font-family: "Inter", sans-serif;
  font-size: 5rem;
  font-weight: 900;
  letter-spacing: -.05em;
  line-height: 1;
  color: var(--ink-3);
  opacity: 0.6;
  margin-bottom: 12px;
}
.err-title {
  font-size: 1.75rem;
  font-weight: 800;
  letter-spacing: -.03em;
  margin: 0 0 10px;
  color: var(--ink);
}
.err-desc {
  font-size: 15px;
  color: var(--ink-2);
  line-height: 1.6;
  margin: 0 0 28px;
}
.err-actions {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 12px;
  flex-wrap: wrap;
}
.err-actions .btn {
  padding: 11px 20px;
  font-size: 14px;
}
@media (max-width: 700px) {
  .err-page {
    padding: 50px 16px 70px;
  }
  .err-code {
    font-size: 4rem;
  }
  .err-title {
    font-size: 1.45rem;
  }
  .err-actions {
    flex-direction: column;
    width: 100%;
    gap: 10px;
  }
  .err-actions .btn {
    width: 100%;
    justify-content: center;
  }
}

/* ================= 무료 배포 (Epic 보라 · Steam 파랑 · GOG 노랑) ================= */
.freebie-grid{
  display:grid; grid-template-columns:repeat(auto-fill, minmax(285px, 1fr));
  gap:14px; margin-top:14px;
}
.freebie-card[data-store="epic"],#freeFilter .chip[data-store="epic"]{
  --store-c:var(--st-epic); --store-btn:var(--st-epic-btn);
  --store-ink:var(--st-epic-ink); --store-soft:var(--st-epic-soft);
}
.freebie-card[data-store="steam"],#freeFilter .chip[data-store="steam"]{
  --store-c:var(--st-steam); --store-btn:var(--st-steam-btn);
  --store-ink:var(--st-steam-ink); --store-soft:var(--st-steam-soft);
}
.freebie-card[data-store="gog"],#freeFilter .chip[data-store="gog"]{
  --store-c:var(--st-gog); --store-btn:var(--st-gog-btn);
  --store-ink:var(--st-gog-ink); --store-soft:var(--st-gog-soft);
}
.freebie-card{
  display:flex; flex-direction:column;
  background:var(--surface);
  border:2px solid var(--store-c, var(--line));
  border-radius:13px; overflow:hidden;
  box-shadow:0 4px 16px -4px var(--store-soft, transparent);
  transition:border-color .15s, box-shadow .15s, transform .15s;
}
.freebie-card:hover{
  border-color:var(--store-c, var(--brand));
  box-shadow:0 10px 26px -6px var(--store-soft, transparent), 0 0 0 1px var(--store-c, var(--brand));
  transform:translateY(-2px);
}
.freebie-card.is-expired{opacity:.62; border-style:dashed; filter:saturate(.55)}
.freebie-media{
  position:relative; aspect-ratio:16/9; background:var(--raised); overflow:hidden;
  border-bottom:1px solid color-mix(in srgb, var(--store-c, var(--line)) 42%, var(--line));
}
.freebie-media img{width:100%; height:100%; object-fit:cover; display:block}
.freebie-media .ph{width:100%; height:100%; font-size:28px}
.freebie-badges{
  position:absolute; top:9px; left:9px; right:9px;
  display:flex; justify-content:space-between; align-items:flex-start; gap:6px;
  pointer-events:none;
}
.store-pill,.freebie-tag{
  display:inline-flex; align-items:center; gap:4px;
  padding:4px 8px; border-radius:7px; font-size:11.5px; font-weight:800;
  line-height:1.2; white-space:nowrap;
}
.store-pill{background:rgba(11,18,32,.86); color:#fff; border:1px solid rgba(255,255,255,.2)}
.store-pill.s-epic{background:rgba(124,58,237,.95); color:#fff; border-color:rgba(221,214,254,.55)}
.store-pill.s-steam{background:rgba(29,78,216,.95); color:#fff; border-color:rgba(147,197,253,.55)}
.store-pill.s-gog{background:rgba(250,204,21,.96); color:#141002; border-color:rgba(20,16,2,.24)}
.store-dot{width:8px; height:8px; border-radius:50%; display:inline-block; flex:none}
.store-dot.s-epic{background:var(--st-epic)}
.store-dot.s-steam{background:var(--st-steam)}
.store-dot.s-gog{background:var(--st-gog)}
#freeFilter .chip{display:inline-flex; align-items:center; gap:6px}
.free-filter-count{font-size:.92em; font-weight:inherit}
#freeFilter .chip[data-store][aria-pressed="false"]:hover{border-color:var(--store-c, var(--ink-3))}
#freeFilter .chip[data-store="epic"][aria-pressed="true"],
#freeFilter .chip[data-store="steam"][aria-pressed="true"],
#freeFilter .chip[data-store="gog"][aria-pressed="true"]{
  background:var(--store-btn); border-color:var(--store-c); color:var(--store-ink);
}
#freeFilter .chip[aria-pressed="true"] .store-dot{background:currentColor; box-shadow:0 0 0 2px rgba(255,255,255,.32)}
#freeFilter .chip[data-store="gog"][aria-pressed="true"] .store-dot{box-shadow:0 0 0 2px rgba(20,16,2,.22)}
.freebie-legend{display:flex; flex-wrap:wrap; align-items:center; gap:6px 12px}
.fb-keys{display:inline-flex; flex-wrap:wrap; align-items:center; gap:10px}
.fb-key{display:inline-flex; align-items:center; gap:5px; font-weight:700; color:var(--ink)}
.freebie-tag{background:rgba(11,18,32,.88); backdrop-filter:blur(4px)}
.freebie-tag.is-free{color:#bef264; border:1px solid rgba(190,242,100,.45)}
.freebie-tag.is-soon{color:#fcd34d; border:1px solid rgba(252,211,77,.45)}
.freebie-tag.is-end{color:#fda4af; border:1px solid rgba(253,164,175,.45)}
.freebie-body{
  flex:1; display:flex; flex-direction:column; gap:8px; padding:13px 14px 14px;
}
.freebie-title{
  margin:0; font-family:"Inter","Gothic A1",sans-serif;
  font-size:16px; font-weight:800; letter-spacing:-.02em; line-height:1.28;
  word-break:keep-all;
}
.freebie-desc{
  margin:0; font-size:12.5px; color:var(--ink-2); line-height:1.5;
  display:-webkit-box; -webkit-line-clamp:2; -webkit-box-orient:vertical; overflow:hidden;
}
.freebie-meta{display:flex; flex-wrap:wrap; gap:6px; font-size:11.5px; color:var(--ink-3)}
.freebie-price{
  display:flex; align-items:baseline; gap:8px; flex-wrap:wrap; margin-top:auto; padding-top:4px;
}
.freebie-price .strike{color:var(--ink-3); text-decoration:line-through; font-size:13px}
.freebie-price .now-free{font-size:17px; font-weight:800; color:var(--deal); letter-spacing:-.02em}
.freebie-price .now-soon{font-size:15px; font-weight:800; color:var(--amber); letter-spacing:-.02em}
.freebie-deadline{
  font-size:12px; font-weight:600; color:var(--ink-2);
  padding:6px 9px; border-radius:8px; background:var(--surface-2); border:1px solid var(--line);
}
.freebie-actions{display:flex; gap:8px; flex-wrap:wrap; margin-top:2px}
.freebie-actions .btn{flex:1; justify-content:center; min-width:110px; padding:8px 12px; font-size:13px}
.freebie-actions .freebie-cta{
  background:var(--store-btn, var(--brand));
  color:var(--store-ink, var(--brand-ink));
  border-color:transparent;
}
.freebie-note-box{
  margin-top:12px; padding:12px 14px; border-radius:10px;
  background:var(--surface); border:1px solid var(--line);
  font-size:13px; color:var(--ink-2); line-height:1.6;
}
.freebie-empty{
  margin-top:14px; padding:26px 18px; border-radius:12px; text-align:center;
  background:var(--surface); border:1px solid var(--line); color:var(--ink-2);
}
.freebie-empty p{margin:0 0 14px; font-size:14px}
.freebie-empty .buyrow{justify-content:center}
@media (max-width:560px){
  .freebie-grid{grid-template-columns:1fr; gap:12px}
}
'''

CSS += """
/* 무료 배포: 상태/기한/CTA 중심, 다른 게임 카드에는 영향 없음 */
.free-page .lead{margin:12px 0 0}
.free-page .lead h1{font-size:28px; margin:0 0 6px}
.free-page .sub{font-size:14px; margin:0}
.free-summary{font-weight:800; margin:10px 0}
.free-summary a{color:var(--brand); text-underline-offset:3px}
.free-summary a:hover{text-decoration:underline}
.free-page #freeFilter{margin:8px 0; gap:6px; flex-wrap:wrap}
.free-page .freebie-note-box{padding:0; margin:8px 0 0; background:none; border:0; font-size:12px}
.free-checked{font-size:11px; color:var(--ink-3); margin:6px 0 0; overflow-wrap:anywhere}
.free-page section{margin-top:22px}
.free-page .sec-head h2{font-size:19px}
.freebie-grid{grid-template-columns:1fr; gap:10px; margin-top:10px}
.freebie-card{display:grid; grid-template-columns:112px minmax(0,1fr) auto; align-items:center;
 gap:14px; padding:12px; border:1px solid var(--line); box-shadow:none}
.freebie-media{aspect-ratio:16/9; border:0; border-radius:7px; width:100%}
.freebie-body{padding:0; min-width:0; gap:4px}
.freebie-store{display:flex; align-items:center; gap:5px; font-size:11px; color:var(--ink-2)}
.freebie-tag{font-size:11px; padding:0; font-weight:500; background:none; backdrop-filter:none}
.freebie-title{font-size:16px; overflow-wrap:anywhere}
.freebie-deadline{background:none; border:0; padding:0; font-size:12px}
.freebie-cta{font-size:13px; min-height:40px; white-space:nowrap}
.freebie-empty{padding:0; margin:10px 0; background:none; border:0; text-align:left}
.freebie-empty p{margin:0; font-size:13px}
@media(max-width:560px){
 .free-page .lead h1{font-size:23px}
 .free-page .sub{font-size:12px}
 .free-page #freeFilter .chip{padding:5px 9px; font-size:12px}
 .freebie-card{grid-template-columns:72px minmax(0,1fr); gap:8px 10px; padding:10px}
 .freebie-cta{grid-column:2; justify-self:start; padding:7px 10px; min-height:36px; font-size:12px}
 .freebie-title{font-size:15px}
 .freebie-store,.freebie-tag{font-size:10px}
 .freebie-deadline{font-size:11px}
}
"""

CSS += """
/* 홈 v2: 소개 옆 무료 카드, 표지를 포함한 두 열 목록 */
.home-intro{display:grid; gap:20px; align-items:center; margin-top:24px}
.home-intro #top{margin:0}
.home-intro #top h1{font-size:32px}
.home-intro .quick-actions{margin-top:14px}
#home-freebies{margin:0; min-width:0}
.home-free-head{display:flex; justify-content:space-between; align-items:center; gap:12px; margin-bottom:8px}
.home-free-head h2{font-size:15px; margin:0}
.home-free-head a,.home-upcoming{font-size:12px; color:var(--brand)}
.home-upcoming{display:block; margin-top:8px; text-align:right}
#home-freebies .freebie-card+.freebie-card{margin-top:8px}
.home-pair{display:grid; gap:26px; align-items:start}
.home-pair>section{margin:0; min-width:0}
.home-pair .sec-head{flex-wrap:wrap; gap:6px 10px}
.home-pair .sec-head h2{font-size:20px}
.home-pair .more{font-size:12px; white-space:nowrap}
.home-pair .sec-note{font-size:11px; line-height:1.5}
.home-intro~section,.home-intro~.group{margin-top:2.5rem}
.home-intro~.group>section{margin-top:2rem}
.home-intro~.group>.group-label+section{margin-top:0}
.deal-shortcuts{display:flex; flex-wrap:wrap; gap:10px; margin:16px 0 0}
.deal-shortcuts section{margin:0}
.deal-shortcuts a{display:block; padding:10px 14px; background:var(--surface); border:1px solid var(--line); border-radius:10px; font-size:14px; color:var(--ink)}
.compact-list{list-style:none; margin:0; padding:0; border-top:1px solid var(--line)}
.compact-row{display:grid; grid-template-columns:18px 96px minmax(0,1fr) minmax(72px,auto); align-items:center; gap:10px; padding:8px 0; min-height:64px; border-bottom:1px solid var(--line); color:var(--ink); text-decoration:none}
.compact-row:hover{background:var(--raised)}
.compact-row:focus-visible{outline:2px solid var(--brand); outline-offset:2px}
.row-marker{color:var(--brand); font-size:12px; font-weight:700; font-variant-numeric:tabular-nums}
.cover-fallback{display:grid; place-items:center; position:relative; overflow:hidden; background:var(--raised); color:var(--ink-2); border-radius:6px; aspect-ratio:16/9}
.cover-fallback img{position:absolute; inset:0; width:100%; height:100%; object-fit:cover}
.row-cover{width:96px; height:54px; font-size:18px}
.row-copy{display:flex; flex-direction:column; gap:4px; min-width:0}
.row-name{font-size:13px; font-weight:700; overflow-wrap:anywhere; line-height:1.35}
.row-meta{font-size:11px; color:var(--ink-2); line-height:1.5; overflow-wrap:anywhere}
.row-copy .chips{margin:0; gap:4px}
.row-copy .t{font-size:10px; padding:2px 4px}
.row-detail{display:flex; flex-direction:column; align-items:flex-end; gap:5px; max-width:130px; font-size:12px; font-variant-numeric:tabular-nums; text-align:right; overflow-wrap:anywhere}
.row-price{display:flex; flex-wrap:wrap; justify-content:flex-end; align-items:center; gap:4px}
.row-price .price{display:flex; flex-wrap:wrap; justify-content:flex-end; gap:3px 5px}
.row-price .now{font-size:13px}
.row-price .strike{font-size:10px}
.row-off{font-size:11px; color:var(--deal); font-weight:700}
.row-detail .price-note{max-width:120px; font-size:10px}
/* 무료 배포: 현재 상세와 예정 목록을 분리하고 모든 설명을 표시 */
.freebie-card{border:2px solid var(--store-c,var(--line)); box-shadow:none; grid-template-columns:120px minmax(0,1fr)}
.freebie-card[hidden]{display:none}
.freebie-card:hover{transform:none}
.freebie-cta{grid-column:2; justify-self:start; font-size:12px; min-height:36px; padding:7px 10px; white-space:normal; text-align:center}
.freebie-card[data-status="active"] .freebie-cta{background:var(--store-btn,var(--brand)); color:var(--store-ink,var(--brand-ink)); border-color:transparent}
.freebie-desc{display:block; overflow:visible; -webkit-line-clamp:unset; margin:4px 0; overflow-wrap:anywhere}
.freebie-meta{color:var(--ink-2); line-height:1.5}
.freebie-price{margin:0; padding:0; gap:5px}
.freebie-detail{grid-template-columns:minmax(140px,32%) minmax(0,1fr); align-items:start; gap:12px 18px; padding:18px}
.freebie-detail .freebie-title{font-size:21px}
.freebie-detail .freebie-body{gap:8px}
.freebie-detail .freebie-cta{align-self:flex-start; font-size:13px; min-height:40px}
.freebie-upcoming{grid-template-columns:96px minmax(0,1fr); gap:8px 12px}
.freebie-upcoming .freebie-media{grid-row:1 / 3}
.freebie-upcoming .freebie-title{font-size:15px}
.freebie-upcoming .freebie-store{font-size:10px}
.freebie-upcoming .freebie-cta{font-size:11px; min-height:32px}
.freebie-home{grid-template-columns:88px minmax(0,1fr) auto; gap:8px 12px; padding:10px}
.freebie-home .freebie-title{font-size:15px}
.freebie-home .freebie-store{font-size:10px; flex-wrap:wrap}
.freebie-home .freebie-deadline{font-size:11px}
.freebie-home .freebie-cta{grid-column:auto; max-width:90px; font-size:11px; padding:7px 8px; word-break:keep-all}
.freebie-home .freebie-price .now-free{font-size:15px}
.freebie-home .freebie-price .strike{font-size:11px}
.free-layout{display:grid; gap:24px; margin-top:22px; align-items:start}
.free-page .free-layout>section{margin-top:0; min-width:0}
.free-layout .freebie-grid{margin-top:12px}
.free-layout .freebie-grid:empty{display:none}
#freePending{margin-top:16px}
#freePending h3{margin:0 0 4px; font-size:14px}
.anchor-alias{display:block; scroll-margin-top:120px}
@media(min-width:1024px){
 .home-intro.has-freebies{grid-template-columns:minmax(0,3fr) minmax(0,2fr); gap:28px}
 .home-pair{grid-template-columns:repeat(2,minmax(0,1fr))}
 .home-pair .compact-section{display:flex; flex-direction:column}
 .home-pair .compact-section>.sec-note{min-height:2.7em}
 .home-pair>section:only-child{grid-column:1 / -1; max-width:700px}
 .free-split{grid-template-columns:minmax(0,2fr) minmax(0,1fr); gap:24px}
 .free-layout:not(.free-split) #freeActiveGrid{grid-template-columns:repeat(2,minmax(0,1fr))}
 .free-layout:not(.free-split) #freeActiveGrid>.freebie-card:only-child{grid-column:1 / -1; max-width:760px}
 .free-layout:not(.free-split) #freeUpcomingGrid{grid-template-columns:repeat(3,minmax(0,1fr))}
 .free-layout:not(.free-split) #freePendingGrid{grid-template-columns:repeat(3,minmax(0,1fr))}
}
@media(max-width:560px){
 .free-page .back{margin:8px 0 4px}
 .free-page #freeFilter{margin:6px 0 4px}
 .free-page .free-layout{margin-top:9px}
 .free-layout .freebie-grid{margin-top:7px}
 nav.jump{justify-content:space-between; overflow-x:visible}
 nav.jump a{font-size:11px; padding:7px 3px; min-height:40px; gap:2px}
 nav.jump a.util{margin-left:0; border-left:0}
 .home-intro{margin-top:12px; gap:14px}
 .home-intro #top h1{font-size:20px; margin:0 0 6px}
 .home-intro #top h1 br{display:none}
 #top .facts{font-size:11px; gap:8px; margin:6px 0}
 #top .quick-actions{display:flex; margin-top:10px; gap:6px}
 #top .quick-actions a{font-size:11px; padding:0 9px; min-height:32px}
 .home-intro~#g-deals{margin-top:10px}
 #g-deals>.group-label{margin-bottom:6px}
 #g-deals #hot .sec-head{margin-bottom:3px; column-gap:7px}
 #g-deals #hot .sec-note{margin:0 0 5px; font-size:12px}
 .home-pair{gap:26px}
 .home-pair .sec-head h2{font-size:18px}
 .compact-row{grid-template-columns:15px 72px minmax(0,1fr) minmax(62px,auto); gap:7px; padding:8px 0}
 .row-cover{width:72px; height:40px}
 .row-name{font-size:12px}
 .row-meta{font-size:10px}
 .row-detail{max-width:94px; font-size:11px}
 .row-price .now{font-size:12px}
 .deal-shortcuts{gap:8px}
 .deal-shortcuts a{font-size:12px; padding:9px 10px}
 .freebie-home{grid-template-columns:72px minmax(0,1fr) auto; gap:7px; padding:9px}
 .freebie-home .freebie-title{font-size:14px}
 .freebie-home .freebie-cta{max-width:74px; min-height:36px}
 .freebie-detail{grid-template-columns:1fr; padding:14px; gap:12px}
 .freebie-detail .freebie-media{max-width:100%}
 .freebie-detail .freebie-title{font-size:19px}
 .freebie-upcoming{grid-template-columns:88px minmax(0,1fr)}
}
.to-top{
  position:fixed; right:18px; bottom:20px; z-index:40;
  width:42px; height:42px; border-radius:999px;
  border:1px solid var(--line); background:var(--surface); color:var(--ink);
  font-size:18px; font-weight:800; line-height:1; cursor:pointer;
  box-shadow:var(--shadow); display:grid; place-items:center;
  transition:transform .15s, border-color .15s, background .15s;
}
.to-top:hover{border-color:var(--brand); background:var(--raised); transform:translateY(-2px)}
.to-top:focus-visible{outline:2px solid var(--brand); outline-offset:2px}
"""
