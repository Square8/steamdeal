"""정적 사이트 생성. GitHub Actions 가 수집 직후 이 파일을 실행한다."""
import hashlib
import html
import json
import logging
import os
import random
import re
import sys
from datetime import date, datetime, timezone, timedelta

import config
import store
import theme
import editorial

KST = timezone(timedelta(hours=9))


def won(v) -> str:
    return f"{v:,}원" if v else "—"


def esc(s) -> str:
    return html.escape(str(s or ""))


# ---------------------------------------------------------------- 차트


def nice_ticks(lo: float, hi: float, target: int = 4) -> list[int]:
    """1/2/2.5/5 x 10^n 계열의 '읽기 좋은' 눈금값을 고른다.
    68,688 같은 값이 축에 찍히지 않게 하고, 눈금 개수가 3~6개가 되도록 step 을 고른다."""
    import math
    span = max(hi - lo, 1e-9)
    mag = 10 ** math.floor(math.log10(span))
    best = None
    # 한 자릿수 위/아래까지 후보를 만들어 개수가 적당한 것을 고른다
    for exp in (mag * 10, mag, mag / 10, mag / 100):
        for m in (1, 2, 2.5, 5):
            step = m * exp
            if step <= 0:
                continue
            first = math.ceil(lo / step) * step
            vals = []
            v = first
            while v <= hi + step * 1e-9:
                vals.append(v)
                v += step
            n = len(vals)
            if n < 2:
                continue
            score = abs(n - target) + (0 if 3 <= n <= 6 else 10)
            ints = sorted(set(int(round(x)) for x in vals))
            if len(ints) < 2:
                continue          # 반올림 후 눈금이 겹치면 쓸 수 없다
            if best is None or score < best[0]:
                best = (score, ints)
    if best is None:
        a, b = int(round(lo)), int(round(hi))
        return [a, b] if a != b else [a]
    return best[1]


def _series(hist: list[dict], end_date: str | None):
    """이력을 (날짜서수, 가격) 목록으로. 가격 행은 '변동 시점'만 있으므로
    마지막 가격을 관측 마지막 날까지 수평으로 이어준다 (그게 실제로 유지된 가격이다)."""
    pts = []
    for h in hist:
        if h["price_final"] <= 0:
            continue
        try:
            pts.append((date.fromisoformat(h["on_date"]).toordinal(), h["price_final"]))
        except (ValueError, TypeError):
            continue
    if not pts:
        return []
    if end_date:
        try:
            eo = date.fromisoformat(end_date).toordinal()
            if eo > pts[-1][0]:
                pts.append((eo, pts[-1][1]))     # 마지막 가격이 오늘까지 유지됨
        except ValueError:
            pass
    return pts


def _step_path(pts, X, Y):
    """계단식 경로. 가격은 다음 변동까지 그대로 유지되므로
    점을 사선으로 잇는 것은 사실과 다르다 (서서히 내린 것처럼 보임)."""
    d = [f"{X(pts[0][0]):.1f},{Y(pts[0][1]):.1f}"]
    for i in range(1, len(pts)):
        d.append(f"{X(pts[i][0]):.1f},{Y(pts[i-1][1]):.1f}")   # 수평 유지
        d.append(f"{X(pts[i][0]):.1f},{Y(pts[i][1]):.1f}")     # 변동 순간 수직
    return " ".join(d)


def price_change_count(points) -> int:
    return sum(a[1] != b[1] for a, b in zip(points, points[1:]))


def sparkline(hist: list[dict], end_date: str | None = None, w=88, h=40) -> str:
    """목록용 미니 추이. 형태만 보여주는 보조 표시이고, 수치는 옆에 숫자로 있다."""
    pts = _series(hist, end_date)
    if len(pts) < 2 or len({p[1] for p in pts}) < 2:
        # 변동이 없으면 '변동 없음'을 평선으로. 없는 기복을 그리지 않는다.
        return (f'<svg class="spark" viewBox="0 0 {w} {h}" aria-hidden="true">'
                f'<line x1="0" y1="{h/2}" x2="{w}" y2="{h/2}" stroke="var(--grid)" '
                f'stroke-width="2" stroke-linecap="round"/></svg>')
    t0, t1 = pts[0][0], pts[-1][0]
    tspan = (t1 - t0) or 1
    lo = min(p[1] for p in pts)
    hi = max(p[1] for p in pts)
    span = (hi - lo) or 1
    pad = 3

    def X(t):
        return (t - t0) / tspan * w

    def Y(v):
        return pad + (1 - (v - lo) / span) * (h - 2 * pad)

    line = _step_path(pts, X, Y)
    area = f"{line} {w:.1f},{h} 0,{h}"
    ex, ey = X(pts[-1][0]), Y(pts[-1][1])
    return (
        f'<svg class="spark" viewBox="0 0 {w} {h}" aria-hidden="true">'
        f'<polygon points="{area}" fill="var(--brand-soft)"/>'
        f'<polyline points="{line}" fill="none" stroke="var(--brand)" stroke-width="2" '
        f'stroke-linejoin="round" stroke-linecap="round"/>'
        f'<circle cx="{ex:.1f}" cy="{ey:.1f}" r="3" fill="var(--brand)" '
        f'stroke="var(--surface)" stroke-width="2"/>'
        f'</svg>'
    )


def detail_chart(hist: list[dict], atl: int, end_date: str | None = None) -> str:
    """상세 가격 추이. x축은 날짜에 비례한다 —
    점을 균등 간격으로 놓으면 '6개월 공백'과 '하루 간격'이 똑같이 보여서 거짓이 된다."""
    pts = _series(hist, end_date)
    if len(pts) < 2:
        return ('<div class="waiting">가격 추적을 시작했습니다.<br>'
                '가격이 한 번이라도 바뀌면 이 자리에 추이가 그려집니다.</div>')

    W, H = 720, 240
    ML, MR, MT, MB = 58, 14, 16, 30
    iw, ih = W - ML - MR, H - MT - MB
    t0, t1 = pts[0][0], pts[-1][0]
    tspan = (t1 - t0) or 1
    vals = [v for _, v in pts]
    lo, hi = min(vals), max(vals)
    if hi == lo:
        pad_v = max(hi * 0.1, 1)
    else:
        pad_v = (hi - lo) * 0.12
    lo_a, hi_a = max(0, lo - pad_v), hi + pad_v

    def X(t):
        return ML + (t - t0) / tspan * iw

    def Y(v):
        return MT + (1 - (v - lo_a) / (hi_a - lo_a)) * ih

    line = _step_path(pts, X, Y)
    area = f"{line} {X(t1):.1f},{MT+ih:.1f} {ML:.1f},{MT+ih:.1f}"

    ticks = []
    for v in nice_ticks(lo_a, hi_a):
        y = Y(v)
        ticks.append(
            f'<line x1="{ML}" y1="{y:.1f}" x2="{W-MR}" y2="{y:.1f}" '
            f'stroke="var(--grid)" stroke-width="1"/>'
            f'<text x="{ML-8}" y="{y+4:.1f}" text-anchor="end" font-size="11" '
            f'fill="var(--ink-3)">{v:,}</text>')

    atl_line = ""
    if atl and lo_a <= atl <= hi_a:
        ay = Y(atl)
        atl_line = (
            f'<line x1="{ML}" y1="{ay:.1f}" x2="{W-MR}" y2="{ay:.1f}" '
            f'stroke="var(--ink-3)" stroke-width="1.5" stroke-dasharray="5 4" opacity=".8"/>'
            # 데이터 위에 겹쳐도 읽히도록 표면색 후광을 두른다
            f'<text x="{W-MR}" y="{ay-7:.1f}" text-anchor="end" font-size="11" '
            f'fill="var(--ink-3)" stroke="var(--surface)" stroke-width="3.5" '
            f'paint-order="stroke" stroke-linejoin="round">추적 중 최저 {atl:,}원</text>')

    d0 = date.fromordinal(t0).isoformat()
    d1 = date.fromordinal(t1).isoformat()
    xlabels = (
        f'<text x="{ML}" y="{H-9}" font-size="11" fill="var(--ink-3)">{d0[2:]}</text>'
        f'<text x="{W-MR}" y="{H-9}" text-anchor="end" font-size="11" '
        f'fill="var(--ink-3)">{d1[2:]}</text>')

    ex, ey = X(t1), Y(pts[-1][1])
    data = json.dumps([{"d": date.fromordinal(t).isoformat(), "v": v,
                        "x": round(X(t), 1), "y": round(Y(v), 1)}
                       for t, v in pts], ensure_ascii=False)

    return f"""<div class="chartwrap">
<svg class="chart" viewBox="0 0 {W} {H}" role="img"
     aria-label="가격 추이 계단 그래프. {d0} {pts[0][1]:,}원부터 {d1} {pts[-1][1]:,}원까지, 변동 {price_change_count(pts)}회.">
  {''.join(ticks)}
  {atl_line}
  <polygon points="{area}" fill="var(--brand-soft)"/>
  <polyline points="{line}" fill="none" stroke="var(--brand)" stroke-width="2"
            stroke-linejoin="round" stroke-linecap="round"/>
  <circle cx="{ex:.1f}" cy="{ey:.1f}" r="4.5" fill="var(--brand)"
          stroke="var(--surface)" stroke-width="2"/>
  {xlabels}
  <line class="cross" x1="0" y1="{MT}" x2="0" y2="{MT+ih}" stroke="var(--ink-3)"
        stroke-width="1" opacity="0"/>
  <circle class="hoverdot" r="4.5" fill="var(--brand)" stroke="var(--surface)"
          stroke-width="2" opacity="0"/>
</svg>
<div class="tip" role="status" aria-live="off"></div>
</div>
<script>
(function(){{
  var pts = {data};
  var svg = document.currentScript.parentNode.querySelector('.chart');
  var wrap = svg.parentNode, tip = wrap.querySelector('.tip');
  var cross = svg.querySelector('.cross'), dot = svg.querySelector('.hoverdot');
  var VB = {W};
  function move(ev){{
    var r = svg.getBoundingClientRect();
    var cx = (ev.touches ? ev.touches[0].clientX : ev.clientX) - r.left;
    var vx = cx / r.width * VB;
    var best = pts[0], bd = Infinity;
    for (var i=0;i<pts.length;i++){{
      var d = Math.abs(pts[i].x - vx);
      if (d < bd){{ bd = d; best = pts[i]; }}
    }}
    cross.setAttribute('x1', best.x); cross.setAttribute('x2', best.x);
    cross.setAttribute('opacity', '.45');
    dot.setAttribute('cx', best.x); dot.setAttribute('cy', best.y);
    dot.setAttribute('opacity', '1');
    tip.innerHTML = '<div class="d">'+best.d+'</div><div class="p">'+
                    best.v.toLocaleString('ko-KR')+'원</div>';
    tip.classList.add('on');
    var px = best.x / VB * r.width;
    tip.style.left = Math.min(Math.max(px - tip.offsetWidth/2, 0), r.width - tip.offsetWidth) + 'px';
    tip.style.top = '2px';
  }}
  function out(){{
    tip.classList.remove('on');
    cross.setAttribute('opacity','0'); dot.setAttribute('opacity','0');
  }}
  svg.addEventListener('mousemove', move);
  svg.addEventListener('mouseleave', out);
  svg.addEventListener('touchmove', move, {{passive:true}});
  svg.addEventListener('touchend', out);
}})();
</script>"""


# ---------------------------------------------------------------- 페이지 골격

DEFAULT_DESC = ("한국어로 할 수 있는 스팀 신작·데모·출시예정 게임을 매일 두 번 자동으로 모읍니다. "
                "원화 가격과 변동 이력도 함께 기록합니다.")


# CSS 를 페이지마다 인라인하면 16.6KB 가 게임 수만큼 복제된다.
# 실측: 게임 8,965개에서 사이트 221MB 중 152MB 가 CSS 중복분이었다.
# 외부 파일 하나로 빼면 그게 사라지고, 방문자 브라우저도 한 번만 받는다.
CSS_HASH = hashlib.sha1(theme.CSS.encode()).hexdigest()[:8]


def abs_url(rel: str) -> str:
    """sitemap·canonical·og:url 은 절대 URL 이어야 한다.
    SITE_URL 이 없으면(로컬 테스트) 상대 경로를 그대로 둔다."""
    base = (config.SITE_URL or "").rstrip("/")
    if base.startswith("http://"):
        base = "https://" + base[7:]
    return f"{base}/{rel.lstrip('./')}" if base else rel


def freshness_info(raw: str | None) -> dict:
    """마지막 수집 완료 시각을 사용자에게 정직한 상태로 바꾼다."""
    if not raw:
        return {"label": "상태 확인 필요", "class": "needs", "display": "시각 없음"}
    try:
        dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        age = (datetime.now(timezone.utc) - dt).total_seconds()
        display = dt.astimezone(KST).strftime("%m-%d %H:%M")
    except (ValueError, TypeError):
        return {"label": "상태 확인 필요", "class": "needs", "display": str(raw)[:16]}
    if age <= 18 * 3600:
        label, cls = "최신 가격", "ok"
    elif age <= 36 * 3600:
        label, cls = "업데이트 지연", "late"
    else:
        label, cls = "데이터 오래됨", "stale"
    return {"label": label, "class": cls, "display": display}


WISHLIST_JS = """<script>
(function(){
  var KEY='steamdeal-wishlist-v1';
  var TARGET_KEY='steamdeal-target-price-v1';
  function read(){
    try { return new Set(JSON.parse(localStorage.getItem(KEY)||'[]').map(String)); }
    catch(e) { return new Set(); }
  }
  function write(set){
    try { localStorage.setItem(KEY, JSON.stringify(Array.from(set))); } catch(e) {}
  }
  function readTargets(){
    try { var raw=JSON.parse(localStorage.getItem(TARGET_KEY)||'{}'); return raw&&typeof raw==='object'?raw:{}; }
    catch(e) { return {}; }
  }
  function writeTargets(targets){
    try { localStorage.setItem(TARGET_KEY, JSON.stringify(targets)); } catch(e) {}
  }
  function paint(){
    var saved=read();
    document.querySelectorAll('[data-wish-id]').forEach(function(btn){
      if(!btn.dataset.wishBound){
        btn.addEventListener('click',function(ev){ ev.preventDefault(); ev.stopPropagation(); toggle(btn); });
        btn.dataset.wishBound='1';
      }
      var on=saved.has(String(btn.dataset.wishId));
      btn.classList.toggle('on',on);
      btn.setAttribute('aria-pressed',String(on));
      var listName=btn.dataset.wishListName || '찜 목록';
      btn.setAttribute('aria-label',on?listName+'에서 삭제':listName+'에 추가');
      if(btn.dataset.wishText){
        btn.textContent=on?'♥ 찜함':btn.dataset.wishText === '1'?'♡ 찜하기':btn.dataset.wishText;
      } else {
        btn.textContent=on?'♥':'♡';
      }
    });
    document.querySelectorAll('.wish-count').forEach(function(el){ el.textContent=saved.size; });
    paintTargetHits();
    paintTargetPanels();
    paintTargetSuggest();
  }
  function toggle(btn){
    var saved=read(), id=String(btn.dataset.wishId);
    if(saved.has(id)) saved.delete(id); else saved.add(id);
    write(saved); paint();
  }
  function freshPrice(checked){
    var days = Math.floor(Date.now() / 86400000) - Date.parse(checked) / 86400000;
    return days >= 0 && days <= MAX_PRICE_AGE;
  }
  function paintTargetHits(){
    var targets=readTargets();
    document.querySelectorAll('.card[data-wish]').forEach(function(card){
      var id=String(card.dataset.wish), target=+targets[id]||0, price=+card.dataset.price||0;
      var chips=card.querySelector('.chips'), flag=card.querySelector('.target-hit-tag');
      var hit=target>0 && freshPrice(card.dataset.priceDate) && price>0 && price<=target;
      card.classList.toggle('target-hit',hit);
      if(hit && !flag){
        if(!chips){
          chips=document.createElement('div'); chips.className='chips';
          var name=card.querySelector('.name'); if(name) name.after(chips);
        }
        flag=document.createElement('span'); flag.className='t target-hit-tag';
        flag.textContent='목표가 도달'; if(chips) chips.prepend(flag);
      } else if(!hit && flag) flag.remove();
    });
  }
  function paintTargetPanels(){
    var targets=readTargets();
    document.querySelectorAll('[data-target-appid]').forEach(function(panel){
      var id=String(panel.dataset.targetAppid), price=+panel.dataset.currentPrice||0;
      var input=panel.querySelector('.target-input'), save=panel.querySelector('.target-save');
      var del=panel.querySelector('.target-del'), result=panel.querySelector('.target-result');
      var target=+targets[id]||0;
      var fresh=freshPrice(panel.dataset.priceDate);
      if(input && !input.dataset.formatBound){
        input.addEventListener('input', function(){
          var val = this.value.replace(/[^0-9]/g, '');
          this.value = val ? Number(val).toLocaleString('ko-KR') : '';
        });
        input.dataset.formatBound='1';
      }
      if(input && document.activeElement!==input) input.value=target?target.toLocaleString('ko-KR'):'';
      if(result){
        if(target){
          var amount = price.toLocaleString('ko-KR') + '원';
          var message = '현재가 ' + amount + ' · 아직 도달하지 않았습니다.';
          if (!fresh) message = '마지막 확인가 ' + amount + ' · 현재 가격 재확인 필요';
          else if (price <= target) message = '🎉 목표가에 도달했습니다. 지금 가격을 확인해보세요.';
          result.innerHTML = '<strong class="current-target">현재 목표가: ' + target.toLocaleString('ko-KR') + '원</strong><br>' + message;
        } else {
          result.textContent = '아직 목표 가격을 저장하지 않았습니다.';
        }
        result.classList.toggle('hit',!!target && fresh && price<=target);
      }
      if(del){
        del.style.display = target ? 'inline-block' : 'none';
        if(!del.dataset.delBound){
          del.addEventListener('click', function(){
            var next=readTargets(); delete next[id]; writeTargets(next); paint();
          });
          del.dataset.delBound='1';
        }
      }
      if(save && !save.dataset.targetBound){
        save.addEventListener('click',function(){
          var n=Number(String(input.value||'').replace(/[^0-9]/g,''));
          var next=readTargets();
          if(n>0){
            next[id]=n;
            var saved=read(); saved.add(id); write(saved);
          } else delete next[id];
          writeTargets(next); paint();
        });
        save.dataset.targetBound='1';
      }
    });
  }
  // 상세의 '지난 할인가를 목표가로' 버튼. 저장은 직접 입력과 같은 목표가·찜 저장소를 쓴다.
  function paintTargetSuggest(){
    var targets=readTargets();
    document.querySelectorAll('.target-suggest[data-appid][data-price]').forEach(function(b){
      var id=String(b.dataset.appid), p=+b.dataset.price||0;
      if(!b.dataset.label) b.dataset.label=b.textContent;
      var on=p>0 && (+targets[id]||0)===p;
      b.textContent=on?'✓ 목표가 '+p.toLocaleString('ko-KR')+'원 저장됨':b.dataset.label;
      b.setAttribute('aria-pressed', on?'true':'false');
      if(b.dataset.suggestBound) return;
      b.dataset.suggestBound='1';
      b.addEventListener('click', function(){
        var next=readTargets(); next[id]=p; writeTargets(next);
        var saved=read(); saved.add(id); write(saved); paint();
      });
    });
  }
  window.steamWishlist={freshPrice:freshPrice,read:read,write:write,paint:paint,toggle:toggle,readTargets:readTargets,writeTargets:writeTargets};
  document.addEventListener('DOMContentLoaded',paint);
})();
</script>""".replace("MAX_PRICE_AGE", str(config.EDITORIAL_MAX_PRICE_AGE_DAYS))

COMPARE_JS = '''<script>
(function(){
  var C_KEY = 'gamedil-compare-v1';
  function readC() {
    try {
      var raw = localStorage.getItem(C_KEY);
      if (!raw) return [];
      var arr = JSON.parse(raw);
      if (!Array.isArray(arr)) return [];

      var dirty = false;
      if (arr.length > 0 && typeof arr[0] === 'string') {
        localStorage.removeItem(C_KEY);
        return [];
      }

      var map = {};
      var out = [];
      for (var i = 0; i < arr.length; i++) {
        var g = arr[i];
        if (!g || typeof g !== 'object') { dirty = true; continue; }

        var appid = Number(g.appid);
        if (isNaN(appid) || appid <= 0) { dirty = true; continue; }

        if (g.adult) { dirty = true; continue; }
        if (map[appid]) { dirty = true; continue; }
        if (out.length >= 3) { dirty = true; continue; }

        var snap = {
          appid: appid,
          name: typeof g.name === 'string' ? g.name : '',
          header_image: typeof g.header_image === 'string' ? g.header_image : '',
          price_final: Math.max(0, Number(g.price_final) || 0),
          is_free: g.is_free === true,
          price_note: typeof g.price_note === 'string' ? g.price_note.slice(0, 200) : '가격 확인일 미확인 · Steam에서 확인하세요',
          discount_pct: Math.max(0, Number(g.discount_pct) || 0),
          lowest_seen: Math.max(0, Number(g.lowest_seen) || 0),
          recent_drop_amount: Math.max(0, Number(g.recent_drop_amount) || 0),
          korean: !!g.korean,
          has_demo: !!g.has_demo,
          review_label: typeof g.review_label === 'string' ? g.review_label : '',
          review_positive_pct: typeof g.review_positive_pct === 'number' || typeof g.review_positive_pct === 'string' ? g.review_positive_pct : '',
          review_count: Math.max(0, Number(g.review_count) || 0),
          players_current: Math.max(0, Number(g.players_current) || 0),
          release_text: typeof g.release_text === 'string' ? g.release_text : '',
          adult: false
        };

        if (JSON.stringify(g) !== JSON.stringify(snap)) dirty = true;

        map[appid] = true;
        out.push(snap);
      }

      if (dirty) {
        try { localStorage.setItem(C_KEY, JSON.stringify(out)); } catch(e) {}
      }
      return out;
    } catch(e) { return []; }
  }
  function writeC(arr) {
    try { localStorage.setItem(C_KEY, JSON.stringify(arr)); } catch(e) {}
  }
  function toggleC(btn) {
    var arr = readC();
    var id = Number(btn.dataset.compareId);
    var idx = -1;
    for (var i = 0; i < arr.length; i++) { if (arr[i].appid === id) idx = i; }
    if (idx > -1) {
      arr.splice(idx, 1);
    } else {
      if (arr.length >= 3) {
        alert('비교함은 최대 3개까지만 담을 수 있습니다.');
        return;
      }
      try {
        var snap = JSON.parse(btn.dataset.snapshot);
        arr.push(snap);
      } catch(e) {}
    }
    writeC(arr);
    paintC();
  }
  function paintC() {
    var arr = readC();
    var hasId = {};
    for (var i = 0; i < arr.length; i++) hasId[arr[i].appid] = true;

    document.querySelectorAll('[data-compare-id]').forEach(function(btn) {
      if (!btn.dataset.compareBound) {
        btn.addEventListener('click', function(ev) { ev.preventDefault(); toggleC(btn); });
        btn.dataset.compareBound = '1';
      }
      var on = !!hasId[btn.dataset.compareId];
      btn.textContent = on ? '비교함에서 제거' : '비교함에 담기';
      btn.classList.toggle('on', on);
      btn.setAttribute('aria-pressed', String(on));
    });
    document.querySelectorAll('.compare-count').forEach(function(el) { el.textContent = arr.length; });
  }
  document.addEventListener('DOMContentLoaded', paintC);
  window.steamCompare = {read: readC, paint: paintC, write: writeC};
})();
</script>'''


SEARCH_NORM_JS = '''function normClean(s) {
  if (!s) return '';
  return s.toLowerCase()
    .replace(/['"’`“”]/g, '')
    .replace(/[-_:,!·/&+~#()[\\]{}?]/g, ' ')
    .replace(/\\s+/g, ' ')
    .trim();
}

// 영문·한글뿐 아니라 한자·가나 등 모든 글자와 숫자를 남긴다.
// (예전엔 a-z0-9가-힣 밖을 지워 '你的“那个”'가 빈 검색어 → 전체 일치가 됐다)
function normCompact(s) {
  if (!s) return '';
  return s.toLowerCase().replace(/[^\\p{L}\\p{N}]/gu, '');
}

// Steam 상점 링크나 AppID 숫자를 붙여넣으면 그 게임만 찾는다.
function queryAppId(q) {
  var m = String(q || '').match(/(?:store\\.steampowered\\.com|steamcommunity\\.com)\\/app\\/(\\d+)/i);
  if (m) return m[1];
  m = String(q || '').trim().match(/^(\\d{3,8})$/);
  return m ? m[1] : '';
}

function nameTier(name, cq, cpq) {
  var cn = normClean(name);
  var cpn = normCompact(name);
  if (cn === cq || cpn === cpq) return 1;
  if (cn.indexOf(cq) === 0 || cpn.indexOf(cpq) === 0) return 2;
  if (cn.indexOf(' ' + cq) !== -1) return 3;
  if (cn.indexOf(cq) !== -1 || cpn.indexOf(cpq) !== -1) return 4;
  return Infinity;
}

// 1이 가장 정확. 검색할 글자가 하나도 없으면(기호만) 아무것도 일치하지 않는다.
// alias 는 config.SEARCH_ALIASES 의 한국어 이름('|'로 이음).
function getMatchTier(name, query, appid, alias) {
  var qid = queryAppId(query);
  if (qid) {
    if (String(appid) === qid) return 1;
    if (!/^\\d+$/.test(String(query).trim())) return Infinity;
  }
  var cq = normClean(query);
  var cpq = normCompact(query);
  if (!cpq) return Infinity;
  if (!cq) cq = cpq;
  var best = nameTier(name, cq, cpq);
  if (alias) {
    var list = String(alias).split('|');
    for (var i = 0; i < list.length; i++) {
      var t = nameTier(list[i], cq, cpq);
      if (t < best) best = t;
    }
  }
  return best;
}'''


def autocomplete_index_json(index_data: list[dict]) -> str:
    # 행 순서는 자동완성 스크립트와 공유한다. 상세 탐색용 데이터는 별도 파일에 둔다.
    rows = [
        [g["appid"], g["name"], g["price"], g["off"], g["soon"], g["free"], g["score"], g["pf"]]
        + ([g["al"]] if g.get("al") else [])
        for g in index_data if not g["adult"]
    ]
    return json.dumps(rows, ensure_ascii=False, separators=(",", ":"))


def autocomplete_js(up: str) -> str:
    script_tmpl = '''<script>
(function(){
  var up = __UP__;
  var indexCache = null;
  var isFetching = false;
  var fetchCallbacks = [];

  __SEARCH_NORM_JS__

  function getIndex(cb) {
    if (indexCache) { cb(indexCache); return; }
    fetchCallbacks.push(cb);
    if (isFetching) return;
    isFetching = true;
    fetch(up + 'assets/game-autocomplete.json')
      .then(function(r){
        if (!r.ok) throw new Error('fetch error');
        return r.json();
      })
      .then(function(data){
        indexCache = Array.isArray(data) ? data : [];
        isFetching = false;
        fetchCallbacks.forEach(function(fn){ fn(indexCache); });
        fetchCallbacks = [];
      })
      .catch(function(){
        isFetching = false;
        fetchCallbacks = [];
      });
  }

  function el(tag, text, cls) {
    var e = document.createElement(tag);
    if (text) e.textContent = text;
    if (cls) e.className = cls;
    return e;
  }

  function setupAutocomplete(input) {
    if (!input || input.dataset.acBound) return;
    input.dataset.acBound = '1';
    input.setAttribute('autocomplete', 'off');

    var wrap = input.parentElement;
    var dropdown = el('div', '', 'ac-dropdown');
    dropdown.setAttribute('role', 'listbox');
    dropdown.style.display = 'none';

    if (wrap && wrap.classList.contains('hsearch')) {
      wrap.appendChild(dropdown);
    } else if (wrap) {
      var container = el('div', '', 'ac-wrap');
      input.parentNode.insertBefore(container, input);
      container.appendChild(input);
      container.appendChild(dropdown);
      wrap = container;
    } else {
      input.parentNode.appendChild(dropdown);
    }

    var activeIdx = -1;
    var currentMatches = [];
    var searchVersion = 0;
    var isComposing = false;

    input.addEventListener('compositionstart', function() { isComposing = true; });
    input.addEventListener('compositionend', function() { isComposing = false; });

    function close() {
      searchVersion++;
      dropdown.style.display = 'none';
      dropdown.innerHTML = '';
      activeIdx = -1;
      currentMatches = [];
    }

    function renderDropdown(matches) {
      currentMatches = matches;
      activeIdx = -1;
      dropdown.innerHTML = '';
      if (matches.length === 0) {
        dropdown.style.display = 'none';
        return;
      }
      dropdown.style.display = 'block';

      matches.forEach(function(row, idx) {
        var [appid, name, price, off, soon, free] = row;
        var fresh = row[7] === 1;
        var a = el('a', '', 'ac-item');
        a.href = up + 'game/' + appid + '.html';
        a.setAttribute('role', 'option');

        var thumb = el('div', '', 'ac-thumb');
        thumb.setAttribute('aria-hidden', 'true');
        thumb.appendChild(el('div', (name || '?').trim().substring(0, 2).toUpperCase(), 'ph'));
        a.appendChild(thumb);

        var info = el('div', '', 'ac-info');
        var nameSpan = el('span', name, 'ac-name');
        info.appendChild(nameSpan);

        var pRow = el('div', '', 'ac-p-row');
        var priceSpan = el('span', '', 'ac-price');
        var currentPrice = +price || 0;
        if (free) {
          priceSpan.textContent = '무료';
        } else if (!currentPrice) {
          priceSpan.textContent = soon ? '출시 전' : '가격 미정';
        } else {
          priceSpan.textContent = (fresh ? '' : '마지막 확인가 ') + currentPrice.toLocaleString('ko-KR') + '원';
        }
        pRow.appendChild(priceSpan);

        if (off && fresh) {
          var offSpan = el('span', '-' + off + '%', 'ribbon ' + (off >= 75 ? 'r-hi' : 'r-lo'));
          pRow.appendChild(offSpan);
        }
        info.appendChild(pRow);
        a.appendChild(info);

        a.addEventListener('mouseenter', function() {
          setActive(idx);
        });

        dropdown.appendChild(a);
      });
    }

    function setActive(idx) {
      var items = dropdown.querySelectorAll('.ac-item');
      items.forEach(function(it, i) {
        if (i === idx) {
          it.classList.add('active');
          it.setAttribute('aria-selected', 'true');
        } else {
          it.classList.remove('active');
          it.setAttribute('aria-selected', 'false');
        }
      });
      activeIdx = idx;
    }

    function search(query) {
      searchVersion++;
      var currentVersion = searchVersion;
      var qTrim = (query || '').trim();
      if (!qTrim) {
        close();
        return;
      }
      getIndex(function(data) {
        if (currentVersion !== searchVersion) return;
        var matches = [];
        for (var i = 0; i < data.length; i++) {
          var row = data[i];
          var tier = getMatchTier(row[1], qTrim, row[0], row[8]);
          if (tier !== Infinity) {
            matches.push({ row: row, tier: tier, score: row[6] });
          }
        }
        matches.sort(function(a, b) {
          if (a.tier !== b.tier) return a.tier - b.tier;
          return b.score - a.score;
        });
        var top = matches.slice(0, 6).map(function(m) { return m.row; });
        renderDropdown(top);
      });
    }

    input.addEventListener('input', function() {
      search(this.value);
    });
    if (input.form) input.form.addEventListener('submit', close);

    input.addEventListener('keydown', function(e) {
      if (e.key === 'Escape') {
        var wasOpen = dropdown.style.display !== 'none';
        close();
        if (wasOpen) e.preventDefault();
        return;
      }
      if (dropdown.style.display === 'none') return;
      var items = dropdown.querySelectorAll('.ac-item');
      if (items.length === 0) return;

      if (e.key === 'ArrowDown') {
        e.preventDefault();
        var next = (activeIdx + 1) % items.length;
        setActive(next);
      } else if (e.key === 'ArrowUp') {
        e.preventDefault();
        var prev = (activeIdx - 1 + items.length) % items.length;
        setActive(prev);
      } else if (e.key === 'Enter') {
        if (isComposing || e.isComposing) return;
        if (activeIdx >= 0 && activeIdx < items.length) {
          e.preventDefault();
          items[activeIdx].click();
        }
      }
    });

    document.addEventListener('click', function(e) {
      if (!wrap || !wrap.contains(e.target)) {
        close();
      }
    });
  }

  function init() {
    var hq = document.querySelector('.hsearch input[name="q"]');
    if (hq) setupAutocomplete(hq);
    var q = document.getElementById('q');
    if (q) setupAutocomplete(q);
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})();
</script>'''
    return script_tmpl.replace('__UP__', json.dumps(up)).replace('__SEARCH_NORM_JS__', SEARCH_NORM_JS)

def own_analytics_tag() -> str:
    """자체 통합 분석 태그 (analytics 프로젝트의 t.js).
    방문·유입·스크롤·웹 속도와 스팀 이동·찜·필터·검색을 자동 수집한다. GA와 독립적으로 동작한다."""
    src = getattr(config, "ANALYTICS_SRC", "").strip()
    if not src:
        return ""
    site = getattr(config, "ANALYTICS_SITE", "").strip() or "gamedil"
    return f'<script defer src="{esc(src)}" data-site="{esc(site)}"></script>'


def ga_tag() -> str:
    """Google Analytics 4 (gtag.js) 태그.
    클라이언트 사이드 측정용이며, 외부 데이터·localStorage와 독립적으로 동작한다."""
    gid = getattr(config, "GA_TRACKING_ID", "").strip()
    if not gid:
        return ""
    return f"""<!-- Google tag (gtag.js) -->
<script async src="https://www.googletagmanager.com/gtag/js?id={esc(gid)}"></script>
<script>
  window.dataLayer = window.dataLayer || [];
  function gtag(){{dataLayer.push(arguments);}}
  gtag('js', new Date());

  gtag('config', '{esc(gid)}');

  document.addEventListener('click', function(e){{
    var a = e.target.closest('a[href*="store.steampowered.com"]');
    if (!a) return;
    var m = a.href.match(new RegExp('/app/([0-9]+)'));
    if (typeof gtag === 'function') {{
      gtag('event', 'steam_store_click', {{
        appid: m ? m[1] : '',
        link_url: a.href
      }});
    }}
  }}, true);
</script>"""


def page(title: str, body: str, updated: str, nav: bool = True,
         desc: str = "", canonical: str = "", og_image: str = "",
         depth: int = 0, freshness: dict | None = None,
         extra_head: str = "", root_path: str = "") -> str:
    """depth: 하위 폴더 깊이. game/xxx.html 은 1 이라 상위 경로가 '../' 가 된다."""
    up = root_path if root_path else "../" * depth
    freshness = freshness or {"label": "자동 갱신 정상", "class": "ok", "display": updated}
    # 메뉴는 홈의 네 묶음(할인·인기·인디·데모·신작·기대작)과 전체 목록, 개인 도구 둘.
    # 10개를 나열하던 때는 모바일에서 절반이 화면 밖이었고, 핫딜·최근 인하·1만원 이하가
    # 서로 무엇이 다른지 메뉴만 보고는 알 수 없었다. 세부 목록은 첫 화면 바로가기로 간다.
    jump = (f"""<nav class="jump" aria-label="주요 탐색">
    <a href="{up}index.html#hot">할인</a>
    <a href="{up}free-games.html">무료 배포</a>
    <a href="{up}index.html#popular">인기</a>
    <a href="{up}index.html#indie">인디·데모</a>
    <a href="{up}index.html#new">신작·기대작</a>
    <a href="{up}index.html#all">전체</a>
    <a class="util" href="{up}my-games.html">내 찜 <span class="wish-count">0</span></a>
    <a href="{up}compare.html">비교 <span class="compare-count">0</span></a>
  </nav>""" if nav else "")
    search = (f"""<form class="hsearch" role="search" action="{up}index.html" method="GET">
    <input type="search" name="q" placeholder="게임 이름 검색" aria-label="게임 이름 검색">
    <button type="submit" aria-label="검색">
      <svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="2"
           aria-hidden="true"><circle cx="7" cy="7" r="4.5"/><path d="M10.5 10.5L15 15"/></svg>
    </button>
  </form>""" if nav else "")
    desc = desc or DEFAULT_DESC
    can = (f'<link rel="canonical" href="{esc(abs_url(canonical))}">'
           if canonical else "")
    og_img = (f'<meta property="og:image" content="{esc(og_image)}">'
              f'<meta name="twitter:card" content="summary_large_image">'
              f'<meta name="twitter:image" content="{esc(og_image)}">'
              if og_image else '<meta name="twitter:card" content="summary">')
    og_u = (f'<meta property="og:url" content="{esc(abs_url(canonical))}">'
            f'\n<meta name="twitter:url" content="{esc(abs_url(canonical))}">'
            if canonical else "")
    # 검색엔진 소유 확인 태그. 값이 없으면 태그 자체를 내보내지 않는다.
    verify = ""
    if config.GOOGLE_VERIFY:
        verify += f'<meta name="google-site-verification" content="{esc(config.GOOGLE_VERIFY)}">'
    if config.NAVER_VERIFY:
        verify += f'<meta name="naver-site-verification" content="{esc(config.NAVER_VERIFY)}">'
    return f"""<!doctype html>
<html lang="ko" data-theme="dark">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="theme-color" content="#0b1220">
<link rel="icon" type="image/svg+xml" href="{up}favicon.svg">
<link rel="apple-touch-icon" href="{up}favicon.svg">
<title>{esc(title)}</title>
<meta name="description" content="{esc(desc)}">
{extra_head}
{verify}
{can}
<meta property="og:type" content="website">
<meta property="og:site_name" content="GameDil">
<meta property="og:locale" content="ko_KR">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(desc)}">
<meta name="twitter:title" content="{esc(title)}">
<meta name="twitter:description" content="{esc(desc)}">
{og_u}
{og_img}
{theme.FONTS}
<link rel="stylesheet" href="{up}style.css?v={CSS_HASH}">
{WISHLIST_JS}
{COMPARE_JS}
{autocomplete_js(up) if nav else ""}
{ga_tag()}
{own_analytics_tag()}
</head>
<body>
<header class="top"><div class="topin">
  <a class="logo" href="{up}index.html">
    <b>Game<i>Dil</i></b>
    <span>{esc(config.SITE_TAGLINE)}</span>
  </a>
  <div class="freshness f-{freshness['class']}" title="스팀 데이터 갱신 상태">
    <span class="live-dot" aria-hidden="true"></span>
    <span class="f-lbl">{esc(freshness['label'])}</span>
    <time class="f-time">({esc(freshness['display'])} 기준)</time>
  </div>
  {search}
  {jump}
</div></header>
<script>
(function() {{
  var header = document.querySelector('header.top');
  if (header && window.ResizeObserver) {{
    new ResizeObserver(function(entries) {{
      var h = entries[0].borderBoxSize ? entries[0].borderBoxSize[0].blockSize : header.offsetHeight;
      document.documentElement.style.setProperty('--header-height', h + 'px');
    }}).observe(header);
  }}

  document.addEventListener('click', function(e) {{
    if (e.button !== 0 || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey || e.defaultPrevented) return;
    var a = e.target.closest('a');
    if (!a || !a.hash || a.hash === '#q=' || a.origin !== location.origin) return;

    var cur = location.pathname.replace(/\\/index\\.html$/, '/');
    var tgt = a.pathname.replace(/\\/index\\.html$/, '/');

    if (cur === tgt) {{
      var targetEl = null;
      try {{ targetEl = document.querySelector(a.hash); }} catch(err) {{}}
      if (targetEl) {{
        e.preventDefault();
        history.replaceState(null, '', location.search + a.hash);
        var prefersReduced = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
        targetEl.scrollIntoView({{ behavior: prefersReduced ? 'auto' : 'smooth' }});
      }}
    }}
  }});
  function initToTop() {{
    var tt = document.getElementById('toTopBtn');
    if (!tt) return;
    function sync() {{ tt.hidden = window.scrollY < 560; }}
    window.addEventListener('scroll', sync, {{ passive: true }});
    tt.addEventListener('click', function() {{
      var red = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
      window.scrollTo({{ top: 0, behavior: red ? 'auto' : 'smooth' }});
    }});
    sync();
  }}
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', initToTop);
  else initToTop();
}})();
</script>
<div class="wrap">
{body}
<footer>
  <p class="updated">가격 기준 시각: {esc(updated)} KST</p>
  <p>가격은 스팀 공식 상점 API(한국 스토어·원화)에서 하루 두 번 자동 수집합니다. 표시 시점과 실제 가격이 다를 수 있으니 구매 전 스팀에서 확인하세요.</p>
  <p>최저가 표시는 가격을 {config.MIN_DAYS_FOR_LOW}일 이상 지켜본 게임에만 답니다. 'GameDil 관측 최저가'는 {config.MIN_DAYS_FOR_ATL}일 이상 관측한 경우이며, 이 사이트가 추적을 시작한 뒤의 최저값이라 스팀의 전체 가격 역사와는 다를 수 있습니다.</p>
  <p>성적 콘텐츠가 포함된 게임은 기본 화면에서 숨겨집니다.</p>
</footer>
</div>
<button type="button" class="to-top" id="toTopBtn" aria-label="맨 위로 이동" hidden>↑</button>
</body>
</html>"""


# ---------------------------------------------------------------- 카드 조각

REVIEW_LABELS = {
    "overwhelmingly positive": "압도적 긍정",
    "very positive": "매우 긍정적",
    "positive": "긍정적",
    "mostly positive": "대체로 긍정적",
    "mixed": "복합적",
    "mostly negative": "대체로 부정적",
    "negative": "부정적",
    "very negative": "매우 부정적",
    "overwhelmingly negative": "압도적 부정",
}


def review_label(g: dict) -> str:
    raw = (g.get("review_desc") or "").strip()
    return REVIEW_LABELS.get(raw.lower(), raw)


def is_overwhelming(g: dict) -> bool:
    raw = (g.get("review_desc") or "").lower()
    return "overwhelmingly positive" in raw or "압도적으로 긍정" in raw


def compact_num(v: int) -> str:
    v = int(v or 0)
    if v >= 10_000:
        return f"{v / 10_000:.1f}만".replace(".0만", "만")
    return f"{v:,}"


def player_stamp(g: dict, fmt: str = "%m/%d %H시") -> str:
    """이 게임의 동접을 마지막으로 '성공' 확인한 한국 시각. store.all_games 가 최근 값만 남긴다."""
    dt = store.parse_utc(g.get("players_at"))
    return dt.astimezone(KST).strftime(fmt) if dt else ""


def player_badge_text(g: dict) -> str:
    players = g.get("players_current") or 0
    stamp = player_stamp(g)
    if not players or not stamp:
        return ""
    # 모바일 카드 폭에 맞게 시각만. 날짜까지는 title·상세에 적는다(값은 항상 24시간 이내).
    # 앞의 점은 CSS(.player-badge::before)가 붙인다.
    return f"{compact_num(players)}명 · {player_stamp(g, '%H시')}"

CHIP_MAX = 3
# 대표 장르를 고를 때 건너뛰는 분류. 게임 성격이 아니라 판매·개발 형태라서
# '어떤 게임이지?'에 답하지 못한다. 이것만 있으면 그대로 쓴다.
GENRE_SKIP = {"인디", "indie", "앞서 해보기", "early access", "무료 플레이", "free to play",
              "대규모 멀티플레이어", "massively multiplayer"}


def main_genre(g: dict) -> str:
    """카드에 붙일 대표 장르 하나. Steam 장르 목록의 순서를 따른다."""
    parts = [x.strip() for x in (g.get("genres") or "").split(",") if x.strip()]
    for x in parts:
        if x.lower() not in GENRE_SKIP:
            return x[:12]
    return parts[0][:12] if parts else ""


def target_suggestions(g: dict) -> list[tuple[str, int]]:
    """목표가 제안: GameDil 이 이미 기록한 값만 쓴다(없는 가격을 만들지 않는다).

    - 최근 기록된 할인가: 가격 이력에서 할인 중이던 가장 최근 기록(현재가보다 쌀 때)
    - 관측 최저가: MIN_DAYS_FOR_LOW 일 이상 지켜봤고 현재가보다 쌀 때
    같은 금액이면 하나만 제시한다.
    """
    curr = g.get("price_final") or 0
    if curr <= 0 or g.get("is_free") or g.get("coming_soon"):
        return []
    out: list[tuple[str, int]] = []
    for h in reversed(g.get("history") or []):
        p = h.get("price_final") or 0
        if h.get("discount_pct") and 0 < p < curr:
            d = str(h.get("on_date") or "")
            when = f" · {int(d[5:7])}/{int(d[8:10])}" if len(d) >= 10 and d[4] == "-" else ""
            out.append((f"최근 기록된 할인가{when}", p))
            break
    days = g.get("days_tracked") or 0
    low = g.get("lowest_seen") or 0
    if days >= config.MIN_DAYS_FOR_LOW and 0 < low < curr and all(p != low for _, p in out):
        out.append((f"{days}일 관측 최저가", low))
    return out


def mark_unreleased_demos(games: list[dict]) -> None:
    """본편에 연결된 데모 앱이 아직 출시 전이면 표시한다(demo_playable 이 쓴다)."""
    unreleased = {g["appid"] for g in games if g.get("app_type") == "demo" and g.get("coming_soon")}
    for g in games:
        if g.get("demo_appid") in unreleased:
            g["demo_unreleased"] = True


def demo_playable(g: dict) -> bool:
    """'지금 받아서 해볼 수 있는 데모'인가. 출시 전 독립 데모와, 연결된 데모가
    아직 안 나온 본편은 뺀다(2026-12-03 점검: CastleBonk Demo 12/21 출시 예정이 목록에 있었다)."""
    if g.get("app_type") == "demo":
        return not g.get("coming_soon")
    return bool(g.get("has_demo")) and not g.get("demo_unreleased")


def chips_for(g: dict, show_atl: bool = True) -> str:
    """게임 성격을 칩으로. 색만으로 뜻을 전하지 않도록 항상 글자를 쓴다."""
    out = []
    if show_atl and price_is_fresh(g) and atl_label(g):
        out.append(atl_label(g))
    if g.get("app_type") == "demo" or g.get("has_demo"):
        out.append('<span class="t demo">데모</span>')
    if g.get("coming_soon"):
        out.append('<span class="t soon">출시예정</span>')
    elif store.is_new_release(g):
        out.append('<span class="t new">신작</span>')
    if g.get("is_free"):
        out.append('<span class="t free">무료</span>')
    if not g.get("korean"):
        out.append('<span class="t nokr">한국어 없음</span>')
    if g.get("adult"):
        out.append('<span class="t adult">성인</span>')
    # 경고(한국어 없음·성인)와 평가는 항상 남기고, 나머지는 앞에서부터 채워 최대 3개.
    # 칩이 4~5개면 좁은 카드에서 두 줄이 되어 가격이 밀려난다.
    must = []
    if review_label(g):
        must.append(f'<span class="t review">{esc(review_label(g))}</span>')
    keep = [c for c in out if 't nokr' in c or 't adult' in c]
    rest = [c for c in out if c not in keep][:max(0, CHIP_MAX - len(keep) - len(must))]
    out = rest + keep + must
    return f'<div class="chips">{"".join(out)}</div>' if out else ""


def atl_label(g: dict) -> str:
    """최저가 표기.

    관측 2일차의 "2일 최저"는 사실상 '수집한 뒤 가격이 안 바뀌었다'는 뜻인데,
    초록 배지로 달면 전체 기간 최저가처럼 읽힐 수 있다. 그래서 아예 달지 않는다.
      30일 미만  → 배지 없음
      30~59일    → "N일 최저" (기간을 밝힌 제한적 주장)
      60일 이상  → "관측 최저가" (MIN_DAYS_FOR_ATL)
    """
    days = g.get("days_tracked", 0)
    if not (g.get("at_lowest") and days >= config.MIN_DAYS_FOR_LOW):
        return ""
    if g.get("atl_trustworthy"):
        return theme.BADGE_ATL
    return f'<span class="t atl">{days}일 최저</span>'


def shot(g: dict, ribbon: bool = True, priority: bool = False) -> str:
    """표지 이미지. 없으면 검은 빈칸 대신 머리글자 자리표시를 쓴다."""
    pct = g.get("discount_pct") or 0
    rib = (f'<span class="ribbon {"r-hi" if pct >= 75 else "r-lo"}">-{pct}%</span>'
           if ribbon and pct and price_is_fresh(g) else "")
    badge = player_badge_text(g)
    playing = (f'<span class="player-badge" title="Steam 동접 · {esc(player_stamp(g, "%m/%d %H:%M"))} KST 확인">'
               f'{esc(badge)}</span>' if badge else "")
    if g.get("header_image"):
        loading = 'loading="eager" fetchpriority="high"' if priority else 'loading="lazy"'
        inner = (f'<img src="{esc(g["header_image"])}" alt="{esc(g["name"])} 표지" '
                 f'{loading} decoding="async">')
    else:
        initial = esc((g.get("name") or "?").strip()[:2].upper())
        inner = f'<div class="ph" aria-hidden="true">{initial}</div>'
    return f'<div class="shot">{inner}{rib}{playing}</div>'


def off_class(pct: int) -> str:
    """할인 '세기'를 세 단계로. 전부 같은 파랑이면 -90% 와 -25% 가 똑같아 보인다.
    색만으로 전하지 않도록 숫자를 항상 함께 쓴다."""
    if pct >= 75:
        return "off-hi"
    if pct >= 50:
        return "off-mid"
    return "off-lo"


def price_is_fresh(g: dict, today: date | None = None) -> bool:
    today = today or datetime.now(timezone.utc).date()
    raw = g.get("checked_at") if g.get("is_free") else g.get("price_last")
    return editorial.fresh_observation(raw, today)


def price_note(g: dict) -> str:
    if g.get("coming_soon"):
        return ""
    raw = g.get("checked_at") if g.get("is_free") else g.get("price_last")
    label = "무료 상태 확인" if g.get("is_free") else "가격 확인"
    try:
        checked = date.fromisoformat(raw or "")
        valid = checked.isoformat() == raw and checked <= datetime.now(timezone.utc).date()
    except (TypeError, ValueError):
        valid = False
    if not valid:
        return f"{label}일 미확인 · Steam에서 확인하세요"
    text = f"{label} {raw} (UTC)"
    return text if price_is_fresh(g) else text + " · 오래된 정보, Steam에서 확인하세요"


def price_note_div(g: dict) -> str:
    """카드의 가격 확인 줄. 최근에 확인한 가격이면 생략한다 — 섹션 안내가 이미 말하고,
    모바일 카드가 한 줄 짧아진다. 오래됐거나 확인일이 없을 때만 경고로 보여준다."""
    note = price_note(g)
    if not note or price_is_fresh(g):
        return ""
    return f'<div class="price-note tagline">{esc(note)}</div>'


def price_html(g: dict) -> str:
    if g.get("is_free"):
        return '<div class="price"><span class="now">무료</span></div>'
    if not g.get("price_final"):
        label = "출시 전" if g.get("coming_soon") else "가격 미정"
        return f'<div class="price"><span class="now">{label}</span></div>'
    was = (f'<span class="strike">{g["price_initial"]:,}원</span>'
           if g.get("price_initial", 0) > g["price_final"] else "")
    prefix = "" if price_is_fresh(g) else "마지막 확인가 "
    return (f'<div class="price"><span class="now">{prefix}{g["price_final"]:,}원</span>'
            f'{was}</div>')


def card(g: dict, big: bool = False, depth: int = 0, priority: bool = False,
         release_schedule: str = "") -> str:
    """카드에는 고를 때 필요한 것만 남긴다: 표지 · 제목 · 성격 · 가격.

    0~100 합성 점수는 뺐다. 이름을 뭘로 바꾸든 한눈에 뜻이 안 잡히고,
    할인 75%·리뷰 83만인 게임이 48점으로 나오면 고장난 숫자로 보인다.
    점수는 목록 정렬에만 내부적으로 쓰고, 근거는 상세에서 문장으로 보여준다.
    """
    score = g.get("score") or 0
    players = g.get("players_current") or 0
    if review_label(g):
        total = g.get("review_total") or g.get("review_count") or 0
        positive = g.get("review_positive_pct")
        if positive is not None:
            rc = f"리뷰 {total:,} · 긍정 {positive}%"
        elif total:
            rc = f"리뷰 {total:,}"
        else:
            rc = ""
    else:
        rc = (f'리뷰 {g["review_count"]:,}' if (g.get("review_count") or 0) >= 10
              else esc(g.get("developer") or ""))
    # 첫 칸은 대표 장르. 표지와 이름만으로는 무슨 게임인지 모르는 경우가 많다.
    genre = esc(main_genre(g))
    rc = " · ".join(x for x in (genre, rc) if x)
    off = g.get("discount_pct") or 0
    if g.get("recent_drop_amount"):
        left = f'<span class="offtag" style="background:var(--accent);">최근 {g["recent_drop_amount"]:,}원 인하</span>'
    elif g.get("is_free"):
        left = ""          # 가격 칸이 이미 '무료'다. 같은 말을 두 번 쓰지 않는다.
    elif off and price_is_fresh(g):
        left = f'<span class="offtag {off_class(off)}">-{off}%</span>'
    else:
        left = ""
    # 왼쪽이 비면 구분선도 없앤다. 빈 줄이 반복되면 그 자체가 잡음이 된다.
    fcls = "card-f" if left else "card-f bare"
    up = "../" * depth
    return f"""<a class="card{' big' if big else ''}" href="{up}game/{g['appid']}.html"
   data-n="{esc(g['name']).lower()}" data-demo="{1 if (g.get('has_demo') or g.get('app_type')=='demo') else 0}"
   data-soon="{g.get('coming_soon') or 0}" data-new="{1 if store.is_new_release(g) else 0}"
   data-kr="{g.get('korean') or 0}" data-adult="{g.get('adult') or 0}"
   data-off="{g.get('discount_pct') or 0}" data-price="{g.get('price_final') or 0}"
   data-price-date="{esc(g.get('price_last'))}" data-score="{score}" data-atl="{1 if price_is_fresh(g) and atl_label(g) else 0}" data-wish="{g['appid']}" data-free="{1 if g.get('is_free') else 0}"
   data-rev="{g.get('review_total') or g.get('review_count') or 0}" data-pos="{g.get('review_positive_pct') if g.get('review_positive_pct') is not None else -1}">
  {shot(g, priority=priority)}
  <button class="wish" type="button" data-wish-id="{g['appid']}" aria-pressed="false"
          aria-label="찜 목록에 추가">♡</button>
  <div class="card-b">
    <div class="name">{esc(g['name'])}</div>
    {f'<div class="tagline">출시 일정 · {esc(release_schedule)}</div>' if release_schedule else ""}
    {chips_for(g)}
    <div class="tagline">{rc}</div>
    <div class="{fcls}">{left}{price_html(g)}</div>
    {price_note_div(g)}
  </div>
</a>"""


def hero(g: dict) -> str:
    why = "".join(f"<li>{esc(w)}</li>" for w in (g.get("why") or [])[:4])
    pct = (f'<span class="pct">-{g["discount_pct"]}%</span>'
           if g.get("discount_pct") else "")
    if g.get("is_free"):
        big = '<span class="big">무료</span>'
    elif g.get("price_final"):
        strike = (f'<span class="strike">{g["price_initial"]:,}원</span>'
                  if g.get("price_initial", 0) > g["price_final"] else "")
        big = f'<span class="big">{g["price_final"]:,}원</span>{strike}{pct}'
    else:
        big = f'<span class="big">{"출시 전" if g.get("coming_soon") else "가격 미정"}</span>'
    dev = f'<p class="dev">{esc(g["developer"])}</p>' if g.get("developer") else ""
    demo_id = g.get("demo_appid") or g["appid"]
    demo_btn = (f'<a class="btn btn-s" href="https://store.steampowered.com/app/{demo_id}/?cc=kr"'
                f' target="_blank" rel="noopener">데모 받기</a>'
                if (g.get("has_demo") or g.get("app_type") == "demo") else "")
    return f"""<section class="hero-sec" id="top">
  <div class="eyebrow">오늘의 한 편</div>
  <div class="hero">
    <a class="hero-img" href="./game/{g['appid']}.html" aria-label="{esc(g['name'])} 상세">
      {shot(g, ribbon=True)}
    </a>
    <div class="hero-body">
      <h2>{esc(g['name'])}</h2>
      {dev}
      {chips_for(g)}
      <p class="desc">{esc((g.get('description') or '')[:150])}</p>
      <ul class="whylist">{why}</ul>
      <div class="hero-price">{big}</div>
      <p class="price-note sec-note">{esc(price_note(g))}</p>
      <div class="buyrow">
        <a class="btn btn-p" href="./game/{g['appid']}.html">자세히 보기</a>
        {demo_btn}
        <a class="btn btn-s" href="https://store.steampowered.com/app/{g['appid']}/?cc=kr"
           target="_blank" rel="noopener">스팀 상점</a>
      </div>
    </div>
  </div>
</section>"""


LIST_RETURN_SOURCE_JS = """<script>
(function() {
  document.addEventListener('click', function(event) {
    if (event.defaultPrevented || event.button !== 0 || event.metaKey ||
        event.ctrlKey || event.shiftKey || event.altKey) return;
    var link = event.target.closest('a[href]');
    if (!link || (link.target && link.target !== '_self') || link.hasAttribute('download')) return;
    var destination = new URL(link.href);
    if (destination.origin !== location.origin ||
        !/\\/game\\/\\d+\\.html$/.test(destination.pathname)) return;
    try {
      sessionStorage.setItem('gd-list-return', JSON.stringify({
        from: location.href, to: destination.href
      }));
      history.replaceState(Object.assign({}, history.state, {gdListY: window.scrollY}), '');
    } catch (_) {}
  });
})();
</script>"""

LIST_RETURN_DETAIL_JS = """<script>
(function() {
  var link = document.querySelector('[data-list-return]');
  var source;
  try {
    var pending = JSON.parse(sessionStorage.getItem('gd-list-return') || 'null');
    sessionStorage.removeItem('gd-list-return');
    source = history.state && history.state.gdListFrom;
    if (!source && pending && pending.to === location.href && document.referrer) {
      var previous = new URL(pending.from);
      var referrer = new URL(document.referrer);
      if (previous.origin === location.origin &&
          previous.origin + previous.pathname + previous.search === referrer.href) {
        source = previous.href;
        history.replaceState(Object.assign({}, history.state, {gdListFrom: source}), '');
      }
    }
    if (!source || new URL(source).origin !== location.origin || history.length < 2) return;
  } catch (_) { return; }
  link.href = source;
  link.addEventListener('click', function(event) {
    if (event.defaultPrevented || event.button !== 0 || event.metaKey ||
        event.ctrlKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    history.back();
  });
})();
</script>"""


# ---------------------------------------------------------------- 홈

def section(sid: str, title: str, note: str, items: list[dict],
            empty: str, rail: bool = False, cap: int = 8,
            more_href: str = "#all", more_text: str = "전체에서 더 보기",
            feature: bool = False, total_count: int | None = None,
            prioritize_first: bool = False) -> str:
    """홈 섹션. 상한은 8개다 — 120개를 세로로 다 쌓으면 모바일에서 2만 픽셀이 되고,
    그러면 아래쪽 섹션은 아무도 못 본다. 나머지는 각자의 목록 페이지로 보낸다."""
    if not items:
        body = f'<div class="grid"><div class="none">{esc(empty)}</div></div>'
        cnt = ""
    else:
        cls = "rail" if rail else "grid"
        # feature: 첫 카드만 2칸으로. 모든 섹션에 쓰면 다시 균일해져서 의미가 없다.
        picked = items[:cap]
        cards = "".join(
            card(g, big=feature and i == 0, priority=prioritize_first and i < 5)
            for i, g in enumerate(picked)
        )
        body = f'<div class="{cls}">{cards}</div>'
        total = total_count if total_count is not None else len(items)
        count_text = f"{total}개 중 {len(picked)}개" if total > len(picked) else f"{total}개"
        cnt = f'<span class="cnt">{count_text}</span>'
    note_html = f'<p class="sec-note">{esc(note)}</p>' if note else ""
    more = (f'<a class="more" href="{esc(more_href)}">{esc(more_text)} →</a>'
            if (more_href and (more_href != "#all" or len(items) > cap)) else "")
    return f"""<section id="{sid}">
  <div class="sec-head"><h2>{esc(title)}</h2>{cnt}{more}</div>
  {note_html}
  {body}
</section>"""


def small_cover(url: str, title: str, cls: str, priority: bool = False) -> str:
    """다운로드 실패도 이름 자리표시로 처리하는 작은 표지."""
    initial = esc((title.strip() or "?")[:2].upper())
    loading = 'loading="eager"' if priority else 'loading="lazy"'
    img = (f'<img src="{esc(url)}" alt="" {loading} decoding="async" '
           'onerror="this.remove()">' if url else "")
    return f'<span class="{cls} cover-fallback"><span aria-hidden="true">{initial}</span>{img}</span>'


def compact_section(sid: str, title: str, note: str, items: list[dict],
                    empty: str, href: str, label: str, ranks: dict | None = None) -> str:
    """표지와 판단 정보를 모은 순위·출시일 목록. 긴 내용은 잘라내지 않는다."""
    rows = []
    now = datetime.now(timezone.utc)
    stamp_key = "players_at" if sid == "popular" else "checked_at"
    stamps = [store.parse_utc(g.get(stamp_key)) for g in items[:8]]
    stamps = [s for s in stamps if s and s <= now]
    if stamps and sid != "selling":
        note += f" · {min(stamps).astimezone(KST):%m/%d %H:%M} 기준 (KST)"
    for i, g in enumerate(items[:8], 1):
        marker = str((ranks or {}).get(g["appid"], i))
        if sid in ("soon", "new"):
            detail = g.get("release_date") or g.get("release_text") or "일정 미정"
        elif sid == "selling":
            detail = f"판매 {marker}위"
        else:
            detail = f'{g.get("players_current", 0):,}명'
        meta = [main_genre(g)]
        total = g.get("review_total") or g.get("review_count") or 0
        pct = g.get("review_positive_pct")
        if total:
            meta.append(f"리뷰 {total:,}" + (f" · 긍정 {pct}%" if pct is not None else ""))
        meta.append("한국어" if g.get("korean") else "한국어 없음")
        if g.get("developer") and not total:
            meta.append(g["developer"])
        at = store.parse_utc(g.get(stamp_key))
        max_age = timedelta(hours=24) if sid == "popular" else timedelta(days=7)
        if at and now - at > max_age:
            meta.append(f"확인 {at.astimezone(KST):%m/%d %H:%M} KST · 재확인 필요")
        price = ""
        if sid == "new" or (g.get("discount_pct") or 0) > 0:
            off = (f'<span class="row-off">-{g["discount_pct"]}%</span>'
                   if (g.get("discount_pct") or 0) > 0 and price_is_fresh(g) else "")
            price = f'<span class="row-price">{off}{price_html(g)}</span>{price_note_div(g)}'
        image_url = g.get("header_image") or f'https://cdn.akamai.steamstatic.com/steam/apps/{int(g["appid"])}/header.jpg'
        media = small_cover(image_url, g["name"], "row-cover")
        badges = chips_for(g) if sid == "new" else ""
        rows.append(f'<li><a class="compact-row" data-wish="{g["appid"]}" href="game/{g["appid"]}.html">'
                    f'<span class="row-marker">{marker}</span>{media}'
                    f'<span class="row-copy"><span class="row-name">{esc(g["name"])}</span>'
                    f'<span class="row-meta">{esc(" · ".join(x for x in meta if x))}</span>{badges}</span>'
                    f'<span class="row-detail"><span>{esc(detail)}</span>{price}</span></a></li>')
    body = ('<ol class="compact-list">' + "".join(rows) + '</ol>' if rows
            else f'<p class="sec-note">{esc(empty)}</p>')
    return f"""<section id="{sid}" class="compact-section">
  <div class="sec-head"><h2>{esc(title)}</h2><a class="more" href="{href}">{esc(label)} →</a></div>
  <p class="sec-note">{esc(note)}</p>{body}
</section>"""


def lead(games: list[dict], safe: list[dict]) -> str:
    """첫 화면 명제 + 숫자 + 목적별 바로가기.

    처음 온 사람은 2초 안에 '여기가 뭐 하는 곳인지' 알아야 한다.
    숫자를 문장 안에 넣으면 "스팀 게임이 78개뿐"으로 읽히므로 명제와 숫자를 분리한다.
    바로가기는 각 목록 페이지로 바로 보낸다. 예전에는 홈 맨 아래 전체 목록으로
    끌어내려서, 모바일에서는 무엇이 바뀌었는지 보이지 않았다.
    """
    n_kr = sum(1 for g in safe if g.get("korean"))
    n_demo = sum(1 for g in safe if g.get("korean")
                 and (g.get("has_demo") or g.get("app_type") == "demo"))
    n_sale = sum(1 for g in safe if g.get("korean") and (g.get("discount_pct") or 0) > 0
                 and price_is_fresh(g))
    facts = [("한국어 게임", n_kr), ("무료 데모", n_demo), ("지금 할인", n_sale)]
    fh = "".join(f"<span>{esc(k)} <b>{v:,}</b></span>" for k, v in facts)
    links = [("recent-drops.html", "📉 최근 인하"),
             ("under-10000.html", "💰 1만원 이하"), ("korean-demo.html", "🎮 무료 데모")]
    qa = "".join(f'<a href="{h}">{t}</a>' for h, t in links)
    return f"""<section class="lead" id="top">
  <h1>한국어 스팀 게임, <br>지금 가격으로 고르기.</h1>
  <p class="facts">{fh}</p>
  <nav class="quick-actions" aria-label="목적별 바로가기">{qa}</nav>
</section>"""


def get_recent_drops(games: list[dict], today: date | None = None) -> list[dict]:
    today = today or datetime.now(timezone.utc).date()
    cutoff = today - timedelta(days=config.RECENT_DROP_DAYS)
    drops = []
    for g in games:
        if g.get("adult") or not g.get("price_final") or g.get("is_free"):
            continue
        # 지금도 그 가격인지 확인하지 못했으면 '내려간 게임'으로 내세우지 않는다.
        if not price_is_fresh(g, today):
            continue

        history = g.get("history", [])
        valid_hist = [h for h in history if h.get("price_final", 0) > 0]
        if len(valid_hist) < 2:
            continue

        last = valid_hist[-1]
        prev = valid_hist[-2]

        try:
            changed_on = date.fromisoformat(last["on_date"])
        except (TypeError, ValueError, KeyError):
            continue
        if not cutoff <= changed_on <= today:
            continue
        if g["price_final"] != last["price_final"]:
            continue

        if prev["price_final"] > last["price_final"]:
            drop_amount = prev["price_final"] - last["price_final"]
            drop_rate = int(round((drop_amount / prev["price_final"]) * 100))

            game_copy = dict(g)
            game_copy["recent_drop_amount"] = drop_amount
            game_copy["recent_drop_rate"] = drop_rate
            game_copy["recent_drop_date"] = last["on_date"]
            drops.append(game_copy)

    drops.sort(key=lambda x: (
        not x.get("korean"),
        -x["recent_drop_amount"],
        -x["recent_drop_rate"],
        x.get("name") or ""
    ))
    return drops


def daily_rotate(items: list[dict], salt: str, pool: int = 24,
                 now: datetime | None = None) -> list[dict]:
    """기준을 통과한 상위 pool개 안에서만 한국 날짜마다 순서를 바꾼다.
    같은 날 다시 빌드해도 순서가 같고, 기준 밖 게임이 끼어들지 않는다."""
    day = (now or datetime.now(KST)).astimezone(KST).date().isoformat()
    head = list(items[:pool])
    random.Random(f"{salt}:{day}").shuffle(head)
    return head + list(items[pool:])


def price_diverse_sample(items: list[dict], cap: int = 8,
                         rotate: str | None = None) -> list[dict]:
    """홈의 저가 게임 미리보기를 네 가격 구간에서 고르게 뽑는다.

    각 구간 안에서는 기존 추천 점수와 평가·인지도 신호 순으로 고르고,
    구간마다 최대 2개씩 번갈아 배치한다. 비어 있는 구간은 다른 구간으로 채운다.
    전체 카테고리 페이지의 필터·정렬에는 영향을 주지 않는다.
    """
    bands = ((1, 1000), (1001, 3000), (3001, 6000), (6001, 10000))
    quality = lambda g: (
        -(g.get("score") or 0),
        -(g.get("review_positive_pct") or 0),
        -(g.get("review_total") or g.get("review_count") or 0),
        -(g.get("players_current") or 0),
        g.get("name") or "",
    )
    groups = [
        sorted([g for g in items if low <= (g.get("price_final") or 0) <= high], key=quality)
        for low, high in bands
    ]
    if rotate:
        # 구간마다 상위 6개 안에서 날마다 다른 2개가 앞에 온다.
        groups = [daily_rotate(group, f"{rotate}:{i}", pool=6) for i, group in enumerate(groups)]
    picked = []
    picked_ids = set()
    for slot in range(2):
        for group in groups:
            if slot < len(group) and len(picked) < cap:
                game = group[slot]
                picked.append(game)
                picked_ids.add(game.get("appid"))
    if len(picked) < cap:
        for game in sorted(items, key=quality):
            if game.get("appid") not in picked_ids:
                picked.append(game)
                picked_ids.add(game.get("appid"))
                if len(picked) >= cap:
                    break
    return picked


def is_indie_recommendation(g: dict) -> bool:
    """Steam 상점 장르 분류와 수집된 전체 리뷰를 기준으로 선별한다."""
    genres = {part.strip().casefold() for part in (g.get("genres") or "").split(",")}
    return bool(
        genres.intersection({"인디", "indie"})
        and g.get("korean") and not g.get("adult") and not g.get("coming_soon")
        and g.get("app_type", "game") == "game"
        and (g.get("review_total") or 0) >= 50
        and (g.get("review_positive_pct") or 0) >= 80
    )


def active_indie_picks(now: datetime | None = None) -> list[int]:
    today = (now or datetime.now(KST)).astimezone(KST).date().isoformat()
    return [p["appid"] for p in config.INDIE_PICKS if today <= p["until"]]


def with_indie_picks(items: list[dict], games: list[dict],
                     now: datetime | None = None) -> list[dict]:
    """설정한 인디 게임을 목록 맨 앞에 둔다. 미수집·성인·출시 전 게임은 넣지 않는다."""
    by_id = {g["appid"]: g for g in games}
    picks: list[dict] = []
    for appid in active_indie_picks(now):
        g = by_id.get(appid)
        if g and not g.get("adult") and not g.get("coming_soon") and g not in picks:
            picks.append(g)
    ids = {g["appid"] for g in picks}
    return picks + [g for g in items if g["appid"] not in ids]


def top_seller_games(top_sellers: dict | None, games: list[dict],
                     now: datetime | None = None) -> tuple[list[dict], str]:
    """Steam 한국 상점 '최고 판매' 목록 순서대로, 수집된 비성인·출시 게임만.
    목록이 TOP_SELLERS_MAX_AGE_HOURS 보다 오래됐거나 미래 시각이면 보여주지 않는다."""
    data = top_sellers or {}
    at = store.parse_utc(data.get("at"))
    now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    if at is None or at > now + timedelta(minutes=5) or \
            now - at > timedelta(hours=config.TOP_SELLERS_MAX_AGE_HOURS):
        return [], ""
    by_id = {g["appid"]: g for g in games if not g.get("adult") and not g.get("coming_soon")}
    items = [by_id[a] for a in data.get("appids") or [] if a in by_id]
    return items, at.astimezone(KST).strftime("%m/%d %H:%M")


def deal_picks(priced: list[dict], exclude: set[int] | None = None,
               cap: int = 8) -> tuple[list[dict], tuple | None]:
    """홈 할인 추천. config.DEAL_TIERS 를 앞 단계부터 채우고, cap 이 차면 멈춘다.

    priced 는 최근 가격을 확인한 게임만 넘긴다. 단계마다 할인율·리뷰 수 순으로 세운 뒤
    날짜별로 순서를 돌린다. 돌려주는 단계는 실제로 쓴 가장 낮은 기준이다(없으면 None)."""
    exclude = exclude or set()
    base = [g for g in priced if g.get("app_type", "game") == "game"
            and not g.get("coming_soon") and not g.get("is_free")
            and g["appid"] not in exclude]
    by_deal = lambda g: (-(g.get("discount_pct") or 0), -(g.get("review_total") or 0))
    picked: list[dict] = []
    used = None
    for d, p, r in config.DEAL_TIERS:
        ids = {g["appid"] for g in picked}
        tier = [g for g in base if g["appid"] not in ids
                and (g.get("discount_pct") or 0) >= d
                and (g.get("review_positive_pct") or 0) >= p
                and (g.get("review_total") or 0) >= r]
        if tier:
            picked += daily_rotate(sorted(tier, key=by_deal), f"hot-{d}-{p}-{r}")
            used = (d, p, r)
        if len(picked) >= cap:
            break
    return picked, used


_FREEBIE_STORES = {
    "epic": {"label": "Epic Games", "cls": "s-epic", "cta": "에픽에서 받기 ↗"},
    "steam": {"label": "Steam", "cls": "s-steam", "cta": "Steam에서 받기 ↗"},
    "gog": {"label": "GOG", "cls": "s-gog", "cta": "GOG에서 받기 ↗"},
}

FREEBIES_JS = r"""<script>
(function(){
  var cards = Array.from(document.querySelectorAll('.freebie-card')).map(function(card){
    var deadline = card.querySelector('.freebie-deadline');
    return {
      card: card,
      deadline: deadline,
      tag: card.querySelector('.freebie-tag'),
      start: Number(deadline.dataset.start),
      expires: Number(deadline.dataset.expires),
      status: card.dataset.status,
      store: card.dataset.store
    };
  });
  var home = document.getElementById('home-freebies');
  var filter = document.getElementById('freeFilter');
  var buttons = filter ? Array.from(filter.querySelectorAll('[data-store]')) : [];
  var lists = filter ? {
    active: document.getElementById('freeActiveGrid'),
    upcoming: document.getElementById('freeUpcomingGrid'),
    pending: document.getElementById('freePendingGrid')
  } : {};
  var extra = home ? JSON.parse(home.dataset.freeExtra) : [];
  var selected = 'all';
  var timer;

  function setText(el, value){
    value = String(value);
    if(el.textContent !== value) el.textContent = value;
  }

  function stateAt(status, start, expires, now){
    if(expires && now >= expires) return 'expired';
    if(status !== 'active' && start) return now >= start ? 'pending' : 'upcoming';
    return status;
  }

  function remaining(diff, upcoming){
    var mins = Math.max(1, Math.floor(diff / 60000));
    if(mins < 60) return mins + (upcoming ? '분 뒤 오픈' : '분 후 마감');
    var hours = Math.floor(mins / 60);
    if(hours < 24) return hours + (upcoming ? '시간 뒤 오픈' : '시간 후 마감');
    var days = Math.floor(hours / 24);
    return upcoming ? 'D-' + days + ' 오픈 예정' : days + '일 남음';
  }

  function refresh(){
    clearTimeout(timer);
    var now = Date.now();
    var next = Infinity;
    var counts = Object.create(null);
    ['all', 'epic', 'steam', 'gog'].forEach(function(shop){
      counts[shop] = {active:0, upcoming:0, pending:0};
    });

    function count(status, start, expires, shop){
      var state = stateAt(status, start, expires, now);
      if(state === 'expired') return state;
      counts.all[state]++;
      if(counts[shop]) counts[shop][state]++;
      if(start > now) next = Math.min(next, start - now);
      if(expires > now) next = Math.min(next, expires - now);
      return state;
    }

    extra.forEach(function(item){ count(item[0], item[1], item[2]); });
    cards.forEach(function(item){
      var state = count(item.status, item.start, item.expires, item.store);
      item.card.hidden = state === 'expired' || (selected !== 'all' && item.store !== selected);
      if(state === 'expired') return;

      var dl = item.deadline;
      var endKst = dl.dataset.endKst;
      var startKst = dl.dataset.startKst;
      if(state === 'pending'){
        setText(item.tag, '무료 여부 확인 대기');
        setText(dl, '시작 시각 경과 · 상점에서 확인' + (startKst ? ' (' + startKst + ' KST)' : ''));
      } else if(state === 'upcoming'){
        setText(item.tag, '무료 예정');
        if(item.start > now){
          setText(dl, remaining(item.start - now, true) + ' · ' + startKst + ' KST');
        }
      } else if(endKst){
        setText(dl, remaining(item.expires - now, false) + ' · ~ ' + endKst + ' KST');
      }

      if(lists[state] && item.card.parentElement !== lists[state]) lists[state].append(item.card);
    });

    var visible = counts[selected];
    if(home){
      var heading = visible.active ? '지금 무료 ' + visible.active + '개' :
        visible.upcoming ? '곧 무료' : '무료 배포 확인 중';
      setText(home.querySelector('h2'), heading);
      var upcomingLink = home.querySelector('.home-upcoming');
      if(upcomingLink){
        upcomingLink.hidden = !visible.upcoming;
        setText(upcomingLink, '곧 무료 ' + visible.upcoming + '개 →');
      }
      home.hidden = !(visible.active || visible.upcoming || visible.pending);
      home.parentElement.classList.toggle('has-freebies', !home.hidden);
    } else if(filter){
      buttons.forEach(function(button){
        var shop = button.dataset.store;
        button.setAttribute('aria-pressed', String(shop === selected));
        setText(button.querySelector('.free-filter-count'), '지금 ' + counts[shop].active + ' · 예정 ' + counts[shop].upcoming);
      });
      setText(document.getElementById('freeActiveCnt'), visible.active + '개');
      setText(document.getElementById('freeActiveSummary'), visible.active);
      setText(document.getElementById('freeUpcomingCnt'), visible.upcoming + '개');
      setText(document.getElementById('freeUpcomingSummary'), visible.upcoming);
      document.getElementById('freeActiveFilterEmpty').hidden = !!visible.active;
      document.getElementById('freeUpcomingEmpty').hidden = !!(visible.upcoming || visible.pending);
      document.getElementById('freePending').hidden = !visible.pending;
      filter.closest('.free-page').querySelector('.free-layout').classList.toggle(
        'free-split', visible.active === 1 && !!(visible.upcoming || visible.pending));
    }
    if(next < Infinity && !document.hidden) timer = setTimeout(refresh, Math.min(next, 60000));
  }

  buttons.forEach(function(button){
    button.addEventListener('click', function(){
      selected = button.dataset.store;
      refresh();
    });
  });
  document.addEventListener('visibilitychange', refresh);
  window.addEventListener('pageshow', refresh);
  refresh();
})();
</script>"""


def _freebie_time_info(iso_raw: str | None) -> tuple[str, int]:
    dt = store.parse_utc(iso_raw)
    if dt is None:
        return "", 0
    return dt.astimezone(KST).strftime("%m/%d %H:%M"), int(dt.timestamp() * 1000)


def _freebie_expiry(it: dict) -> int:
    _, end_ms = _freebie_time_info(it.get("end_at"))
    if end_ms:
        return end_ms
    checked = store.parse_utc(it.get("checked_at"))
    return int((checked + store.FREEBIE_MAX_AGE).timestamp() * 1000) + 1 if checked else 0


def epic_sized(url: str, width: int) -> str:
    """에픽 CDN 원본(2560px PNG, 약 1MB)을 표시 크기 JPEG 로 받는다. 다른 주소는 그대로."""
    if not url.startswith("https://cdn1.epicgames.com/") or "?" in url:
        return url
    return f"{url}?h={width * 9 // 16}&quality=medium&resize=1&w={width}"


def freebie_card(it: dict, game_ids: set[int], variant: str = "detail", priority: bool = False) -> str:
    """홈 요약·현재 상세·예정 목록을 같은 상태/가격 규칙으로 표시한다."""
    st = str(it.get("store") or "")
    meta = _FREEBIE_STORES.get(st, {"label": st.upper(), "cls": ""})
    status = it.get("status") or "active"
    title = str(it.get("title") or "")
    img = epic_sized(str(it.get("image_url") or ""), 960 if variant == "detail" and status == "active" else 320)
    media = small_cover(img, title, "freebie-media", priority)
    start_kst, start_ms = _freebie_time_info(it.get("start_at"))
    end_kst, end_ms = _freebie_time_info(it.get("end_at"))
    upcoming = status != "active"
    if status == "pending":
        deadline = f"시작 시각 경과 · 상점에서 확인 ({start_kst} KST)" if start_kst else "상점에서 확인"
    elif upcoming:
        deadline = f"시작 {start_kst} KST" if start_kst else "시작일 상점 확인"
    else:
        deadline = f"{end_kst} KST 마감" if end_kst else "마감일 상점 확인"
    shop = {"epic": "에픽", "steam": "Steam", "gog": "GOG"}.get(st, meta["label"])
    cta = "상점 미리보기 ↗" if upcoming else f"{shop}에서 무료로 받기 ↗"
    if variant == "home" and not upcoming:
        cta = "무료로 받기 ↗"
    label = {"pending": "무료 여부 확인 대기", "upcoming": "무료 예정"}.get(status, "한시 무료 소장")
    original = it.get("original_price_text") or ""
    if not original and it.get("original_price") and it.get("currency", "KRW") == "KRW":
        original = f'{it["original_price"]:,}원'
    was = f'<span class="strike">{esc(original)}</span><span aria-hidden="true">→</span>' if original else ""
    price = ("" if upcoming else f'<div class="freebie-price">{was}<strong class="now-free">0원</strong></div>')
    info = ""
    if variant == "detail":
        bits = ["한국어 지원" if it.get("korean") else "게임 내 한국어 지원 여부는 상점에서 확인"]
        if it.get("genres"):
            bits.append(it["genres"])
        if it.get("review_total"):
            bits.append(f'리뷰 {it["review_total"]:,}')
        if it.get("review_positive_pct") is not None:
            bits.append(f'긍정 {it["review_positive_pct"]}%')
        if it.get("review_desc"):
            bits.append(review_label(it))
        if it.get("developer"):
            bits.append(it["developer"])
        info = f'<div class="freebie-meta">{esc(" · ".join(bits))}</div>'
        if it.get("description"):
            info += f'<p class="freebie-desc">{esc(it["description"])}</p>'
    button_cls = "btn-s" if upcoming else "btn-p"
    action = (f'<a class="btn {button_cls} freebie-cta" href="{esc(it["url"])}" '
              f'target="_blank" rel="noopener" aria-label="{esc(title)} · {cta}">{cta}</a>')
    detail = variant == "detail"
    return f"""<article class="freebie-card freebie-{variant}" data-store="{esc(st)}" data-status="{status}">
  {media}
  <div class="freebie-body">
    <span class="freebie-store"><i class="store-dot {meta['cls']}" aria-hidden="true"></i>{esc(meta['label'])} · <span class="freebie-tag">{label}</span></span>
    <h3 class="freebie-title">{esc(title)}</h3>
    {price}
    <div class="freebie-deadline" data-start="{start_ms}" data-expires="{_freebie_expiry(it)}" data-start-kst="{esc(start_kst)}" data-end-kst="{esc(end_kst)}">{esc(deadline)}</div>
    {action + info if detail else ""}
  </div>
  {"" if detail else action}
</article>"""


def home_freebies_section(freebies: dict | None, game_ids: set[int]) -> str:
    """소개 옆에 현재 최대 3개, 예정만 있으면 1개를 표지와 함께 표시한다."""
    active = (freebies or {}).get("active") or []
    upcoming = (freebies or {}).get("upcoming") or []
    if not active and not upcoming:
        return ""
    selected = active[:3] if active else upcoming[:1]
    omitted = active[3:] + upcoming if active else upcoming[1:]
    extra = [[it.get("status") or "active", _freebie_time_info(it.get("start_at"))[1], _freebie_expiry(it)]
             for it in omitted]
    cards = "".join(freebie_card(it, game_ids, "home", priority=True) for it in selected)
    title = f"지금 무료 {len(active)}개" if active else "곧 무료"
    upcoming_link = (f'<a class="home-upcoming" href="free-games.html#upcoming">곧 무료 {len(upcoming)}개 →</a>'
                     if upcoming else "")
    return f"""<section id="home-freebies" aria-label="무료 배포" data-free-extra="{esc(json.dumps(extra))}">
  <div class="home-free-head"><h2>{title}</h2><a href="free-games.html">전체 보기 →</a></div>
  {cards}{upcoming_link}
</section>"""


def build_free_games(freebies: dict, game_ids: set[int], updated: str, freshness: dict) -> str:
    """에픽게임즈·Steam·GOG 기간 한정 무료 배포 전용 페이지."""
    active = freebies.get("active") or []
    upcoming = freebies.get("upcoming") or []
    pending = freebies.get("pending") or []

    filter_btns = []
    for shop, label in (("all", "전체"), ("epic", "에픽게임즈"), ("steam", "Steam"), ("gog", "GOG")):
        all_stores = shop == "all"
        now_count = sum(all_stores or it.get("store") == shop for it in active)
        upcoming_count = sum(all_stores or it.get("store") == shop for it in upcoming)
        dot = "" if all_stores else f'<i class="store-dot s-{shop}" aria-hidden="true"></i>'
        filter_btns.append(
            f'<button type="button" class="chip" data-store="{shop}" aria-pressed="{str(all_stores).lower()}">'
            f'{dot}{label} <span class="free-filter-count">지금 {now_count} · 예정 {upcoming_count}</span></button>'
        )

    active_cards = "".join(freebie_card(it, game_ids, priority=i < 2) for i, it in enumerate(active))
    upcoming_cards = "".join(freebie_card(it, game_ids, "upcoming", priority=len(active) <= 1 and i < 2)
                             for i, it in enumerate(upcoming))
    pending_cards = "".join(freebie_card(it, game_ids, "upcoming") for it in pending)
    upcoming_block = f"""<section id="upcoming-free">
  <span id="upcoming" class="anchor-alias" aria-hidden="true"></span>
  <div class="sec-head">
    <h2>🗓️ 곧 무료 예정</h2>
    <span class="cnt" id="freeUpcomingCnt">{len(upcoming)}개</span>
  </div>
  <p class="sec-note">공개된 시작 일정입니다. 배포 여부는 시작 후 상점에서 확인하세요.</p>
  <div class="freebie-grid" id="freeUpcomingGrid">{upcoming_cards}</div>
  <div class="freebie-empty" id="freeUpcomingEmpty"{' hidden' if upcoming or pending else ''}>
    <p>선택한 상점에 예정된 무료 배포 정보가 없습니다.</p>
  </div>
  <div id="freePending"{'' if pending else ' hidden'}>
    <h3>무료 여부 확인 대기</h3>
    <p class="sec-note">공개된 시작 시각이 지났습니다. 상점에서 현재 가격을 확인하세요.</p>
    <div class="freebie-grid" id="freePendingGrid">{pending_cards}</div>
  </div>
</section>"""

    schema = {
        "@context": "https://schema.org",
        "@type": "CollectionPage",
        "name": "무료 배포 게임 — 에픽게임즈·Steam·GOG",
        "url": abs_url("free-games.html"),
        "description": "에픽게임즈·Steam(-100%)·GOG 기간 한정 무료 영구 소장 게임 목록과 마감 시각 안내.",
    }
    if active:
        schema["mainEntity"] = {
            "@type": "ItemList",
            "numberOfItems": len(active),
            "itemListElement": [
                {
                    "@type": "ListItem",
                    "position": idx,
                    "name": it.get("title"),
                    "url": it.get("url"),
                }
                for idx, it in enumerate(active[:20], 1)
            ],
        }
    _schema_json = (json.dumps(schema, ensure_ascii=False, indent=2)
                    .replace("<", "\\u003c").replace(">", "\\u003e"))
    extra_head = f'<script type="application/ld+json">\n{_schema_json}\n</script>'
    og_img = epic_sized(next((x.get("image_url") for x in (active + upcoming) if x.get("image_url")), ""), 1200)

    checked_parts = []
    for name, label in (("epic", "에픽"), ("steam", "Steam"), ("gog", "GOG")):
        raw_stamp = (freebies.get("checked_at") or {}).get(name)
        checked_dt = store.parse_utc(raw_stamp)
        if checked_dt:
            local_dt = checked_dt.astimezone(KST)
            full_stamp = local_dt.strftime("%Y-%m-%d %H:%M KST")
            short_stamp = local_dt.strftime("%m/%d %H:%M")
            checked_parts.append(f'{label} <time datetime="{esc(raw_stamp)}" title="{full_stamp}">{short_stamp}</time>')
        else:
            checked_parts.append(f"{label} 미확인")
    checked_line = " · ".join(checked_parts)
    body = f"""<div class="free-page"><a class="back" href="index.html">← 홈으로</a>
<section class="lead">
  <h1>무료 배포 게임</h1>
  <p class="sub">에픽·Steam·GOG에서 확인한 기간 한정 무료 소장 게임입니다.</p>
  <p class="free-summary" aria-live="polite"><a href="#active-free">지금 받기 <span id="freeActiveSummary">{len(active)}</span></a> · <a href="#upcoming-free">예정 <span id="freeUpcomingSummary">{len(upcoming)}</span></a></p>
  <div class="presets" id="freeFilter" role="group" aria-label="상점별 보기">{"".join(filter_btns)}</div>
  <div class="freebie-note-box">
    받기 전 상점에서 0원인지 확인하세요. 체험판·구독 전용은 제외합니다.
  </div>
  <p class="free-checked">마지막 확인 (KST) · {checked_line}</p>
</section>

<div class="free-layout{' free-split' if len(active) == 1 and (upcoming or pending) else ''}">
<section id="active-free">
  <div class="sec-head">
    <h2>🎁 지금 무료로 영구 소장</h2>
    <span class="cnt" id="freeActiveCnt">{len(active)}개</span>
  </div>
  <div class="freebie-grid" id="freeActiveGrid">{active_cards}</div>
  <div class="freebie-empty" id="freeActiveFilterEmpty"{' hidden' if active else ''}>
    <p>확인한 범위에서 현재 무료 배포 없음</p>
  </div>
</section>

{upcoming_block}
</div>
{FREEBIES_JS}</div>"""

    return page(
        "무료 배포 게임 — 에픽게임즈·Steam·GOG 한시 무료 소장 — GameDil",
        body,
        updated,
        canonical="free-games.html",
        desc="이번 주 에픽게임즈 무료 게임, Steam -100% 한시 무료, GOG 무료 배포 소식을 마감 시각과 함께 모아봅니다.",
        og_image=og_img,
        freshness=freshness,
        extra_head=extra_head,
    )


CREATE_CARD_JS = """
  function createCard(g) {
    var a = document.createElement('a');
    a.className = 'card';
    a.href = 'game/' + g.appid + '.html';

    a.dataset.n = g.n;
    a.dataset.demo = g.demo;
    a.dataset.soon = g.soon;
    a.dataset.new = g.new;
    a.dataset.kr = g.kr;
    a.dataset.adult = g.adult;
    a.dataset.off = g.off;
    a.dataset.free = g.free;
    a.dataset.price = g.price;
    a.dataset.priceDate = g.price_date || '';
    a.dataset.score = g.score;
    a.dataset.atl = g.atl;
    a.dataset.wish = g.appid;
    a.dataset.rev = g.r_tot;
    a.dataset.pos = g.r_pct !== null && g.r_pct !== undefined ? g.r_pct : -1;

    var shot = document.createElement('div');
    shot.className = 'shot';

    if (g.img && (g.img.indexOf('http://') === 0 || g.img.indexOf('https://') === 0)) {
      var img = document.createElement('img');
      img.src = g.img;
      img.alt = g.name + ' 표지';
      img.loading = 'lazy';
      img.decoding = 'async';
      shot.appendChild(img);
    } else {
      var ph = document.createElement('div');
      ph.className = 'ph';
      ph.setAttribute('aria-hidden', 'true');
      ph.textContent = (g.name || '?').trim().substring(0, 2).toUpperCase();
      shot.appendChild(ph);
    }

    if (g.off && g.pf) {
      var rib = document.createElement('span');
      rib.className = 'ribbon ' + (g.off >= 75 ? 'r-hi' : 'r-lo');
      rib.textContent = '-' + g.off + '%';
      shot.appendChild(rib);
    }

    if (g.players && g.p_at) {
      var playing = document.createElement('span');
      playing.className = 'player-badge';
      var compact = g.players >= 10000 ? (g.players / 10000).toFixed(1).replace('.0', '') + '만' :
                    g.players >= 1000 ? (g.players / 1000).toFixed(1).replace('.0', '') + '천' : g.players;
      playing.textContent = compact + '명 · ' + g.p_at;
      playing.title = 'Steam 동접 · ' + (g.p_full || g.p_at) + ' KST 확인';
      shot.appendChild(playing);
    }
    a.appendChild(shot);

    var wishBtn = document.createElement('button');
    wishBtn.className = 'wish';
    wishBtn.type = 'button';
    wishBtn.dataset.wishId = g.appid;
    wishBtn.setAttribute('aria-pressed', 'false');
    wishBtn.setAttribute('aria-label', '찜 목록에 추가');
    wishBtn.textContent = '♡';
    a.appendChild(wishBtn);

    var cardB = document.createElement('div');
    cardB.className = 'card-b';

    var nameDiv = document.createElement('div');
    nameDiv.className = 'name';
    nameDiv.textContent = g.name;
    cardB.appendChild(nameDiv);
    if (g.rel) {
      // 출시예정 목록을 다른 순서로 다시 그려도 서버 카드와 같은 '출시 일정' 줄을 유지한다.
      var relDiv = document.createElement('div');
      relDiv.className = 'tagline';
      relDiv.textContent = '출시 일정 · ' + g.rel;
      cardB.appendChild(relDiv);
    }

    var chips = [];
    if (g.r_lbl) chips.push({cls: 'review', txt: g.r_lbl});
    if (g.atl && g.atl_txt) chips.push({cls: 'atl', txt: g.atl_txt});
    if (g.demo) chips.push({cls: 'demo', txt: '데모'});
    if (g.soon) chips.push({cls: 'soon', txt: '출시예정'});
    else if (g.new) chips.push({cls: 'new', txt: '신작'});
    if (g.free) chips.push({cls: 'free', txt: '무료'});
    if (g.kr_ov) chips.push({cls: 'kr-ov', txt: '압도적 한국어'});
    chips = chips.slice(0, 3);

    if (chips.length > 0) {
      var cDiv = document.createElement('div');
      cDiv.className = 'chips';
      for (var i=0; i<chips.length; i++) {
        var sp = document.createElement('span');
        sp.className = 't ' + chips[i].cls;
        sp.textContent = chips[i].txt;
        cDiv.appendChild(sp);
      }
      cardB.appendChild(cDiv);
    }

    var rc = '';
    if (g.r_lbl) {
      rc = '리뷰 ' + g.r_tot.toLocaleString('ko-KR');
      if (g.r_pct !== null && g.r_pct !== undefined) rc += ' · 긍정 ' + g.r_pct + '%';
    } else {
      if (g.r_tot >= 10) rc = '리뷰 ' + g.r_tot.toLocaleString('ko-KR');
      else rc = g.dev || '';
    }
    if (g.gen) rc = g.gen + (rc ? ' · ' + rc : '');

    var tagline = document.createElement('div');
    tagline.className = 'tagline';
    tagline.textContent = rc;
    cardB.appendChild(tagline);

    var hasLeft = g.recent_drop || g.free || (g.off && g.pf);
    var fDiv = document.createElement('div');
    fDiv.className = hasLeft ? 'card-f' : 'card-f bare';

    if (g.recent_drop) {
      var drp = document.createElement('span');
      drp.className = 'offtag';
      drp.style.background = 'var(--accent)';
      drp.textContent = '최근 ' + g.recent_drop.toLocaleString('ko-KR') + '원 인하';
      fDiv.appendChild(drp);
    } else if (g.free) {
      // nothing for left side when free
    } else if (g.off && g.pf) {
      var offCls = g.off >= 75 ? 'off-hi' : (g.off >= 50 ? 'off-mid' : 'off-lo');
      var offTag = document.createElement('span');
      offTag.className = 'offtag ' + offCls;
      offTag.textContent = '-' + g.off + '%';
      fDiv.appendChild(offTag);
    }

    var pDiv = document.createElement('div');
    pDiv.className = 'price';
    var nowSp = document.createElement('span');
    nowSp.className = 'now';

    if (g.free) {
      nowSp.textContent = '무료';
      pDiv.appendChild(nowSp);
    } else if (!g.price) {
      nowSp.textContent = g.soon ? '출시 전' : '가격 미정';
      pDiv.appendChild(nowSp);
    } else {
      nowSp.textContent = (g.pf ? '' : '마지막 확인가 ') + g.price.toLocaleString('ko-KR') + '원';
      pDiv.appendChild(nowSp);
      if (g.p_init > g.price) {
        var wasSp = document.createElement('span');
        wasSp.className = 'strike';
        wasSp.textContent = g.p_init.toLocaleString('ko-KR') + '원';
        pDiv.appendChild(wasSp);
      }
    }
    fDiv.appendChild(pDiv);

    cardB.appendChild(fDiv);
    if (!g.pf) {
      var observation = document.createElement('div');
      observation.className = 'price-note tagline';
      observation.textContent = g.price_note || '가격 확인일 미확인 · Steam에서 확인하세요';
      cardB.appendChild(observation);
    }
    a.appendChild(cardB);
    return a;
  }
"""


def build_index(games: list[dict], updated: str, freshness: dict | None = None, recent_drops: list[dict] | None = None,
                top_sellers: dict | None = None, freebies: dict | None = None) -> str:
    # 기본 화면은 성적 콘텐츠를 제외한다. 전체 탐색기에서 토글로 켤 수 있다.
    safe = [g for g in games if not g.get("adult")]
    korean = [g for g in safe if g.get("korean")]

    # 동접은 최근 24시간 안에 '성공' 확인한 값만 쓴다(store.all_games 가 오래된 값을 지운다).
    # 후보가 없으면 빈 상태를 보여준다. 리뷰 수 순위를 동접 인기처럼 대신 보여주지 않는다.
    player_pool = [g for g in korean if (g.get("players_current") or 0) > 0
                   and g.get("players_at") and not g.get("coming_soon")]
    popular = sorted(player_pool, key=lambda g: (-(g.get("players_current") or 0),
                                                  -(g.get("review_count") or 0)))
    popular_title = "🔥 많이 플레이 중인 한국어 게임"
    popular_note = f"Steam 전 세계 동접 · 최근 {config.PLAYER_FRESH_HOURS}시간 내 확인"

    # 홈 추천 섹션끼리 같은 게임을 다시 보여주지 않는다(화면 순서대로 먼저 나온 곳에 둔다:
    # 할인 추천 → 인디 → 데모).
    # 인기·판매 상위·출시 임박·신작은 순위·날짜 목록이라 제외하지 않는다.
    seen: set[int] = set()

    def unseen(items: list[dict], cap: int = 8) -> list[dict]:
        out = [g for g in items if g["appid"] not in seen]
        seen.update(g["appid"] for g in out[:cap])
        return out

    # 최근 가격 확인(UTC 0~2일)이 안 된 게임은 홈 추천 어디에도 올리지 않는다.
    priced = [g for g in korean if price_is_fresh(g)]
    hot, hot_tier = deal_picks(priced, seen)
    seen.update(g["appid"] for g in hot[:8])
    hot_title = "💸 지금 눈여겨볼 할인"
    if hot_tier is None:
        hot_note = "최근 2일 안에 가격을 확인한 한국어 게임만 고릅니다."
    else:
        d, p, r = hot_tier
        hot_note = f"할인 {d}% 이상 · Steam 긍정률 {p}% 이상 · 리뷰 {r:,}개 이상 · 최근 2일 안에 확인한 가격"

    selling, selling_stamp = top_seller_games(top_sellers, safe)

    under_10k = sorted([g for g in priced if 0 < (g.get("price_final") or 0) <= 10000],
                       key=lambda g: g.get("price_final") or 0)
    indie_spec = next(spec for spec in LANDINGS if spec["slug"] == "indie-games")
    indie_games = unseen(with_indie_picks(
        daily_rotate(sorted([g for g in safe if is_indie_recommendation(g)
                             and price_is_fresh(g)], key=indie_spec["sort"]), "indie"),
        [g for g in safe if price_is_fresh(g) and g["appid"] not in seen]))
    demos = unseen(daily_rotate(sorted([g for g in priced if demo_playable(g)],
                                       key=lambda g: -(g.get("review_count") or 0)), "demo"))
    fresh = sorted([g for g in korean if store.is_new_release(g)],
                   key=lambda g: (g.get("release_date") or "", g.get("name") or ""),
                   reverse=True)
    today = store.release_today()
    upcoming = [g for g in korean if store.is_upcoming_release(g, today)]
    # 홈의 ‘출시 임박’은 날짜가 있는 본편만. 일정 미정은 출시예정 전용 목록에서 볼 수 있다.
    soon = sorted([g for g in upcoming if g.get("app_type", "game") == "game"
                   and store.upcoming_release_date(g) is not None],
                  key=lambda g: (g["release_date"], -(g.get("review_count") or 0), g.get("name") or ""))
    top = (hot or popular or demos or under_10k or fresh or soon or safe or games)[0]

    days = max((g.get("days_tracked", 0) for g in games), default=0)
    n_demo = sum(1 for g in korean if g.get("has_demo") or g.get("app_type") == "demo")
    n_soon = len(upcoming)
    n_kr = sum(1 for g in safe if g.get("korean"))
    tiles = "".join(
        f'<div class="tile"><div class="k">{k}</div><div class="v">{v}</div></div>'
        for k, v in [
            ("한국어 지원", f'{n_kr:,}<small>개</small>'),
            ("데모 가능", f'{n_demo:,}<small>개</small>'),
            ("출시예정", f'{n_soon:,}<small>개</small>'),
            ("추적 게임", f'{len(games):,}<small>개</small>'),
            ("수집 일수", f'{days:,}<small>일</small>'),
        ]
    )

    # 최저가 판정은 관측 30일부터 배지로 나간다.
    # 그 전까지는 왜 최저가 표시가 없는지 밝혀두는 편이 낫다.
    # 홈에 미리 그려두는 카드 수를 제한한다. 전량을 그리면 index.html 이
    # 게임 9천개에서 6.9MB 가 되고(실측) 모바일에서 열리지 않는다.
    # 상한을 넘으면 추천 점수 높은 순으로 자르고, 그 사실을 화면에 밝힌다.
    shown_games = sorted(safe, key=lambda g: -(g.get("score") or 0))[:24]
    all_note = ""

    atl_note = ("" if days >= config.MIN_DAYS_FOR_LOW else
                f'<p class="sec-note">가격 추적은 {days}일째입니다. '
                f'최저가 표시는 {config.MIN_DAYS_FOR_LOW}일이 모여야 나옵니다.</p>')

    game_ids = {int(g["appid"]) for g in games}
    home_freebies = home_freebies_section(freebies, game_ids)
    free_js = FREEBIES_JS if home_freebies else ""

    body = f"""
<div class="home-intro{' has-freebies' if home_freebies else ''}">
{lead(games, safe)}
{home_freebies}
</div>

<div class="group" id="g-deals"><p class="group-label">할인</p>
{section("hot", hot_title, hot_note, hot,
         "최근 가격을 확인한 할인 중 조건에 맞는 게임이 없습니다.", rail=True, cap=8,
         more_href="hot-deals.html", more_text="할인 전체", prioritize_first=True)}
<div class="deal-shortcuts" aria-label="할인 더 찾기">
  <section id="drop"><a href="recent-drops.html">📉 최근 인하 전체 →</a></section>
  <section id="under-10000"><a href="under-10000.html">💰 1만원 이하 전체 →</a></section>
  <a href="hot-deals.html?budget=1&amp;low=1">1만원 이하 + 관측 최저가 →</a>
</div>
</div>

<div class="group" id="g-trend"><p class="group-label">인기</p>
<div class="home-pair">
{compact_section("popular", popular_title, popular_note, popular,
         "최근 확인한 동접 정보가 없습니다. 다음 수집 후 다시 표시됩니다.",
         "popular-games.html", "인기 게임 전체")}
{compact_section("selling", "🛒 Steam 한국 판매 상위",
         f"Steam 한국 판매 원순위 · {selling_stamp} 기준 (KST) · 성인 제외",
         selling, "", "#all", "전체에서 더 보기",
         ranks={int(appid): i for i, appid in enumerate((top_sellers or {}).get("appids", []), 1)}) if selling else ""}
</div>
</div>

<div class="group" id="g-discover"><p class="group-label">인디·데모</p>
{section("indie", "🌱 인디게임 추천",
         "Steam 인디 장르 · 한국어 지원 · 전체 리뷰 50개 이상 · 긍정률 80% 이상 · GameDil이 고른 게임 포함", indie_games,
         "아직 추천 기준에 맞는 인디게임이 없습니다.", rail=True, cap=8,
         more_href="indie-games.html", more_text="인디 추천 전체")}
{section("demo", "🎮 사기 전에 해보는 무료 데모",
         "한국어로 먼저 플레이해보고 고를 수 있는 게임입니다. 리뷰가 많은 게임 중에서 날마다 순서가 바뀝니다.", demos,
         "한국어 데모가 아직 수집되지 않았습니다.", rail=True,
         more_href="korean-demo.html", more_text="무료 데모 전체")}
</div>

<div class="group" id="g-new"><p class="group-label">신작·기대작</p>
<div class="home-pair">
{compact_section("new", "✨ 방금 나온 한국어 신작", "최근 출시일 순", fresh,
         "한국어 신작 목록이 아직 비어 있습니다.", "korean-new.html", "신작 전체")}
{compact_section("soon", "🚀 출시 임박 기대작",
         "출시일이 오늘부터인 본편 · 일정 미정은 전체 목록에서 확인",
         soon, "확인한 출시일이 있는 예정작이 없습니다.", "korean-soon.html", "출시예정 전체")}
</div>
</div>
{atl_note}

<section id="all">
  <div class="sec-head"><h2 id="allTitle">전체 게임에서 찾기</h2>
    <span class="cnt" id="cnt" aria-live="polite">{len(games)}개</span></div>
  {all_note}
  <div class="tools">
    <input type="search" id="q" placeholder="게임 이름 검색" aria-label="게임 이름 검색">
    <select id="sort" aria-label="정렬 기준">
      <option value="score">추천순</option>
      <option value="pos">평가 좋은 순</option>
      <option value="rev">리뷰 많은 순</option>
      <option value="cheap">낮은 가격순</option>
      <option value="exp">높은 가격순</option>
      <option value="off">할인율순</option>
      <option value="name">이름순</option>
    </select>
    <label class="sw"><input type="checkbox" id="adult"> 성인 게임 포함</label>
  </div>
  <div class="presets">
    <button class="chip" data-f="all" aria-pressed="true">전체</button>
    <button class="chip" data-f="demo" aria-pressed="false">데모 있음</button>
    <button class="chip" data-f="soon" aria-pressed="false">출시예정</button>
    <button class="chip" data-f="new" aria-pressed="false">신작</button>
    <button class="chip" data-f="kr" aria-pressed="false">한국어</button>
    <button class="chip" data-f="cheap" aria-pressed="false">1만원 이하</button>
    <button class="chip" data-f="off50" aria-pressed="false">50% 이상 할인</button>
    <button class="chip" data-f="wish" aria-pressed="false">♡ 찜 목록 <span class="wish-count">0</span></button>
    <button class="chip reset-btn" id="resetBtn" style="display:none;" aria-label="필터 초기화">🔄 초기화</button>
  </div>
  <div class="presets" aria-live="polite" id="lsortMsg" style="margin-bottom:12px; font-size:13px; color:var(--ink-2); display:none;"></div>
  <div class="grid" id="list">{"".join(card(g) for g in shown_games)}
    <div class="none" id="noneMsg" hidden>조건에 맞는 게임이 없습니다.</div>
  </div>
  <div class="morewrap" id="moreWrap" hidden>
    <button class="morebtn" id="moreBtn" type="button">더 보기</button>
  </div>
</section>

<div class="tiles">{tiles}</div>

<script>
(function(){{
  var PAGE=24, shown=PAGE;
  var list=document.getElementById('list'), q=document.getElementById('q'), hq=document.querySelector('.hsearch input[name="q"]');
  var sort=document.getElementById('sort'), adult=document.getElementById('adult');
  var msg=document.getElementById('noneMsg'), cnt=document.getElementById('cnt'), allTitle=document.getElementById('allTitle');
  var moreWrap=document.getElementById('moreWrap'), moreBtn=document.getElementById('moreBtn');
  var chips=document.querySelectorAll('.presets .chip');
  var lsortMsg=document.getElementById('lsortMsg');
  var f='all';
  // 상세에서 뒤로 왔을 때 보던 자리로 돌아간다. 필터·검색·정렬은 주소에 있고,
  // 스크롤 위치와 '더 보기'로 펼친 개수만 이 탭의 sessionStorage 에 둔다.
  var restore = null;
  try {{
    var nav = performance.getEntriesByType && performance.getEntriesByType('navigation')[0];
    if (nav && nav.type === 'back_forward') restore = JSON.parse(sessionStorage.getItem('gd-home-pos') || 'null');
  }} catch(e) {{}}

  var indexData = null;
  var fetchPromise = null;

{CREATE_CARD_JS}

  function loadIndex() {{
    if (indexData) return Promise.resolve(indexData);
    if (fetchPromise) return fetchPromise;

    msg.hidden = false;
    msg.innerHTML = '<p>게임 목록 불러오는 중...</p>';

    fetchPromise = fetch('assets/game-search-index.json')
      .then(function(r) {{
        if (!r.ok) throw new Error('fetch error');
        return r.json();
      }})
      .then(function(data) {{
        indexData = data;
        return data;
      }})
      .catch(function(e) {{
        msg.innerHTML = '';
        var pErr = document.createElement('p');
        pErr.textContent = '목록을 불러오지 못했습니다. 새로고침 후 다시 시도해주세요.';
        msg.appendChild(pErr);
        msg.hidden = false;
        throw e;
      }});
    return fetchPromise;
  }}

  var observer = new IntersectionObserver(function(entries) {{
    if (entries[0].isIntersecting) {{
      if (!fetchPromise) loadIndex().then(render).catch(function(){{}});
      observer.disconnect();
    }}
  }});
  var allSec = document.getElementById('all');
  if (allSec) observer.observe(allSec);

  {SEARCH_NORM_JS}

  function keep(g){{
    if (g.adult===1 && !adult.checked) return false;
    var qVal = (q.value||'').trim();
    if (qVal && getMatchTier(g.name, qVal, g.appid, g.al) === Infinity) return false;
    if (f==='demo'  && g.demo!==1) return false;
    if (f==='soon'  && (g.soon!==1 || g.release_overdue)) return false;
    if (f==='new'   && g.new!==1)  return false;
    if (f==='kr'    && g.kr!==1)   return false;
    if (f==='cheap' && !(g.pf && g.price>0 && g.price<=10000)) return false;
    if (f==='off50' && (!g.pf || g.off<50))    return false;
    if (f==='wish' && window.steamWishlist && !window.steamWishlist.read().has(String(g.appid))) return false;
    return true;
  }}

  function cmp(a,b){{
    var qVal = (q.value||'').trim();
    if (qVal) {{
      var ta = getMatchTier(a.name, qVal, a.appid, a.al);
      var tb = getMatchTier(b.name, qVal, b.appid, b.al);
      if (ta !== tb) return ta - tb;
    }}
    var s=sort.value;
    if (s === 'pos') {{
      var pa = a.r_pct !== null ? a.r_pct : -1; var pb = b.r_pct !== null ? b.r_pct : -1;
      if (pa !== pb) return pb - pa;
      var ra = a.r_tot || 0; var rb = b.r_tot || 0;
      if (ra !== rb) return rb - ra;
      return a.n.localeCompare(b.n, 'ko');
    }}
    if (s === 'rev') {{
      var ra = a.r_tot || 0; var rb = b.r_tot || 0;
      if (ra !== rb) return rb - ra;
      return a.n.localeCompare(b.n, 'ko');
    }}
    if (s === 'cheap' || s === 'exp') {{
      var free_a = (a.price === 0 && a.free === 1);
      var free_b = (b.price === 0 && b.free === 1);
      var pa = (a.price !== undefined && a.price > 0) ? a.price : (free_a ? 0 : null);
      var pb = (b.price !== undefined && b.price > 0) ? b.price : (free_b ? 0 : null);

      if (pa === null && pb !== null) return 1;
      if (pb === null && pa !== null) return -1;

      if (pa !== null && pb !== null && pa !== pb) return s === 'cheap' ? pa - pb : pb - pa;
      return a.n.localeCompare(b.n, 'ko');
    }}
    if (s === 'off') {{
      var oa = a.off || 0; var ob = b.off || 0;
      if (oa !== ob) return ob - oa;
      return a.n.localeCompare(b.n, 'ko');
    }}
    if (s === 'name') return a.n.localeCompare(b.n, 'ko');
    return b.score - a.score;
  }}

  function render(){{
    if (!indexData) return;
    var vis=indexData.filter(keep);
    vis.sort(cmp);

    var txt = f === 'demo' ? '가격·할인은 본편 기준이며 데모는 무료입니다' : '';
    if (sort.value === 'pos') txt = (txt ? txt + ' / ' : '') + '긍정률 기준, 동률은 리뷰 수';
    lsortMsg.textContent = txt;
    lsortMsg.style.display = txt ? 'block' : 'none';

    list.innerHTML = '';
    for (var i = 0; i < Math.min(shown, vis.length); i++) {{
      list.appendChild(createCard(vis[i]));
    }}
    list.appendChild(msg);

    var qVal = (q.value||'').trim();
    if (allTitle) {{
      if (qVal) {{
        allTitle.textContent = '‘' + qVal + '’ 검색 결과';
      }} else {{
        allTitle.textContent = '전체 게임에서 찾기';
      }}
    }}

    var hasFilter = f !== 'all' || qVal !== '' || sort.value !== 'score' || adult.checked;
    var resetBtn = document.getElementById('resetBtn');
    if(resetBtn) resetBtn.style.display = hasFilter ? 'inline-block' : 'none';

    if(vis.length === 0){{
      msg.innerHTML = '';
      msg.removeAttribute('data-ta-no-results');
      if (qVal) {{
        msg.setAttribute('data-ta-no-results', '');  // 통합 분석: 결과 없는 검색어로 기록
        var p = document.createElement('p');
        p.textContent = '‘' + qVal + '’와 일치하는 게임을 찾지 못했습니다.';
        msg.appendChild(p);

        var clearBtn = document.createElement('button');
        clearBtn.type = 'button';
        clearBtn.className = 'btn btn-s';
        clearBtn.style.marginTop = '10px';
        clearBtn.textContent = '검색어를 지우고 전체 게임 보기';
        clearBtn.addEventListener('click', function() {{
          if (q) q.value = '';
          if (hq) hq.value = '';
          updateQuery('q', '');
          apply();
        }});
        msg.appendChild(clearBtn);
      }} else if (f === 'wish') {{
        var pWish = document.createElement('p');
        pWish.textContent = '찜한 게임이 없습니다. 마음에 드는 게임을 찜해보세요.';
        msg.appendChild(pWish);
      }} else {{
        var pOther = document.createElement('p');
        pOther.textContent = '조건에 맞는 게임이 없습니다. 검색어나 필터를 넓혀보세요.';
        msg.appendChild(pOther);
      }}
      msg.hidden = false;
    }} else {{
      msg.hidden = true;
    }}
    cnt.textContent = vis.length+'개';
    moreWrap.hidden = vis.length<=shown;
    if (restore) {{
      var r = restore; restore = null;
      if (r.shown > shown) {{ shown = r.shown; render(); }}
      window.scrollTo(0, r.y || 0);
      return;
    }}
    moreBtn.textContent = '더 보기 ('+Math.min(shown,vis.length)+' / '+vis.length+')';

    if (window.steamWishlist && window.steamWishlist.paint) window.steamWishlist.paint();
    if (window.steamCompare && window.steamCompare.paint) window.steamCompare.paint();
  }}

  function updateQuery(k, v) {{
    var u = new URL(location.href);
    if (v) {{
      u.searchParams.set(k, v);
    }} else {{
      u.searchParams.delete(k);
    }}
    history.replaceState(null, '', u.pathname + u.search + u.hash);
  }}

  window.addEventListener('pagehide', function(){{
    try {{
      sessionStorage.setItem('gd-home-pos', JSON.stringify({{
        y: window.scrollY, shown: shown, loaded: Boolean(fetchPromise)
      }}));
    }} catch(e) {{}}
  }});

  function apply(){{
    var sv = sort.value;
    updateQuery('sort', sv === 'score' ? '' : sv);
    updateQuery('f', f === 'all' ? '' : f);
    if (!indexData) {{
      loadIndex().then(render).catch(function(){{}});
    }} else {{
      shown=PAGE;
      render();
    }}
  }}
  moreBtn.addEventListener('click',function(){{ shown+=PAGE; render(); }});

  function handleInput(v, deferLoad) {{
    if (q) q.value = v;
    if (hq) hq.value = v;
    var trimmed = (v || '').trim();
    updateQuery('q', trimmed);
    if (deferLoad && !indexData) return;
    apply();
  }}

  if (q) q.addEventListener('input', function() {{ handleInput(q.value); }});
  if (hq) {{
    hq.addEventListener('input', function() {{ handleInput(hq.value, true); }});
    hq.form.addEventListener('submit', function(event) {{
      event.preventDefault();
      handleInput(hq.value);
      if (allSec) allSec.scrollIntoView();
    }});
  }}

  sort.addEventListener('change',apply);
  adult.addEventListener('change',apply);
  chips.forEach(function(c){{
    c.addEventListener('click',function(){{
      chips.forEach(function(x){{ x.setAttribute('aria-pressed',String(x===c)); }});
      f=c.dataset.f; apply();
    }});
  }});
  var resetBtnNode = document.getElementById('resetBtn');
  if(resetBtnNode) {{
    resetBtnNode.addEventListener('click', function(){{
      if (q) q.value = '';
      if (hq) hq.value = '';
      sort.value = 'score';
      adult.checked = false;
      var allChip = document.querySelector('.presets .chip[data-f="all"]');
      if (allChip) allChip.click();
      updateQuery('q', '');
      updateQuery('sort', '');
      apply();
    }});
  }}

  window.syncURL=function(){{
    var params = new URLSearchParams(window.location.search);
    var searchStr = params.get('q');
    var sortStr = params.get('sort');
    var fStr = params.get('f');
    var fChip = fStr ? document.querySelector('.presets .chip[data-f="' + fStr.replace(/[^a-z0-9]/gi, '') + '"]') : null;
    f = fChip ? fStr : 'all';
    chips.forEach(function(x){{ x.setAttribute('aria-pressed', String(x.dataset.f === f)); }});
    var h = location.hash||'';
    var v = '';

    if (searchStr !== null) {{
      v = searchStr;
    }} else if (h.indexOf('#q=') === 0) {{
      v = h.slice(3);
      try {{ v=decodeURIComponent(v); }} catch(e) {{}}
      var u = new URL(location.href);
      u.searchParams.set('q', v);
      u.hash = '';
      history.replaceState(null, '', u.pathname + u.search + u.hash);
    }}

    if (q) q.value = v;
    if (hq) hq.value = v;

    if (sortStr) {{
      var opts = Array.from(sort.options).map(function(o) {{ return o.value; }});
      if (opts.indexOf(sortStr) !== -1) {{
        sort.value = sortStr;
      }} else {{
        sort.value = 'score';
        updateQuery('sort', '');
      }}
    }} else {{
      sort.value = 'score';
    }}

    if (restore && restore.loaded === false) {{
      window.scrollTo(0, restore.y || 0);
      restore = null;
    }} else if (searchStr !== null || h.indexOf('#q=') === 0 || sortStr !== null || fChip || restore) {{
      apply();
      if (!restore && (searchStr !== null || h.indexOf('#q=') === 0)) {{
        document.getElementById('all').scrollIntoView();
      }}
    }} else if (indexData) {{
      apply();
    }}
  }};
  window.addEventListener('hashchange', window.syncURL);
  window.addEventListener('popstate', window.syncURL);
  window.syncURL();
}})();
</script>
{free_js}
{LIST_RETURN_SOURCE_JS}
"""
    schema = {
        "@context": "https://schema.org",
        "@type": "WebSite",
        "name": "GameDil",
        "url": abs_url("/"),
        "potentialAction": {
            "@type": "SearchAction",
            "target": abs_url("/") + "?q={search_term_string}",
            "query-input": "required name=search_term_string"
        }
    }
    _schema_json = (json.dumps(schema, ensure_ascii=False, indent=2)
                    .replace('<', '\\u003c').replace('>', '\\u003e'))
    extra_head = f'<script type="application/ld+json">\n{_schema_json}\n</script>'
    return page("GameDil — 지금 많이 하는 한국어 게임과 검증된 핫딜",
                body, updated, canonical="/",
                og_image=(top.get("header_image") or ""),
                freshness=freshness,
                desc=(f"한국어 스팀 게임 {n_kr:,}개의 현재 인기와 원화 가격을 추적합니다. "
                      f"한국어 데모 {n_demo}개, 출시예정 {n_soon}개를 매일 두 번 자동 갱신."),
                extra_head=extra_head)


# ---------------------------------------------------------------- 상세

def _shot_full_url(url: str) -> str:
    """Steam 600x338 썸네일 URL을 1920x1080 고화질 URL로 바꾼다."""
    return url.replace(".600x338.", ".1920x1080.", 1) if ".600x338." in url else url


def media_main(g: dict) -> str:
    """상세 페이지 Steam 스타일 통합 미디어 갤러리 (트레일러 + 스크린샷 전환·확대).

    트레일러·스크린샷을 한 뷰어 안에 묶어 썸네일 클릭·화살표로 전환한다.
    둘 다 없으면 표지 이미지로 폴백한다."""
    urls = [u.strip() for u in (g.get("screenshots") or "").split("\n") if u.strip()]
    poster = g.get("movie_poster") or g.get("header_image") or (urls[0] if urls else "")
    mp4, webm = g.get("movie_mp4") or "", g.get("movie_webm") or ""
    has_video = bool(mp4 or webm)
    if not has_video and not urls:
        return f'<div class="dmedia">{shot(g, ribbon=False)}</div>'

    items = []
    if has_video:
        is_hls = ".m3u8" in mp4
        src = ""
        if webm:
            src += f'<source src="{esc(webm)}" type="video/webm">'
        if mp4:
            if is_hls:
                src += f'<source src="{esc(mp4)}" type="application/vnd.apple.mpegurl">'
            else:
                src += f'<source src="{esc(mp4)}" type="video/mp4">'
        alt = (f'<img src="{esc(g["header_image"])}" alt="{esc(g["name"])} 표지">'
               if g.get("header_image") else "")
        hls_attr = f' data-hls="{esc(mp4)}"' if is_hls else ""
        stage_main = (
            f'<video class="dvid" playsinline muted loop controls preload="none" '
            f'poster="{esc(poster)}" aria-label="{esc(g["name"])} 트레일러"{hls_attr}>'
            f'{src}{alt}</video>'
            f'<img class="dmedia-img" alt="{esc(g["name"])} 게임 화면" decoding="async" hidden>'
        )
        items.append({"kind": "video", "thumb": poster, "full": "", "label": f"{g['name']} 트레일러"})
    else:
        first_full = _shot_full_url(urls[0])
        stage_main = (
            f'<img class="dmedia-img" src="{esc(first_full)}" data-fb="{esc(urls[0])}" '
            f'alt="{esc(g["name"])} 스크린샷 1" loading="eager" fetchpriority="high" decoding="async">'
        )

    for i, u in enumerate(urls, 1):
        items.append({"kind": "image", "thumb": u, "full": _shot_full_url(u), "label": f"{g['name']} 스크린샷 {i}"})

    nav_html = ""
    thumbs_html = ""
    if len(items) >= 2:
        nav_html = (
            '<button type="button" class="dmedia-nav prev" aria-label="이전 미디어">&#8249;</button>'
            '<button type="button" class="dmedia-nav next" aria-label="다음 미디어">&#8250;</button>'
        )
        thumbs = []
        for idx, it in enumerate(items):
            active = " is-active" if idx == 0 else ""
            sel = "true" if idx == 0 else "false"
            play_badge = '<span class="dthumb-play" aria-hidden="true">&#9654;</span>' if it["kind"] == "video" else ""
            full_attr = f' data-full="{esc(it["full"])}"' if it["full"] else ""
            thumb_inner = (
                f'<img src="{esc(it["thumb"])}" alt="" loading="lazy" decoding="async">'
                if it["thumb"] else '<span class="dthumb-ph" aria-hidden="true">&#9654;</span>'
            )
            thumbs.append(
                f'<button type="button" class="dthumb{active}" role="tab" aria-selected="{sel}" '
                f'data-idx="{idx}" data-kind="{it["kind"]}" data-thumb="{esc(it["thumb"])}"{full_attr} '
                f'aria-label="{esc(it["label"])}">{thumb_inner}{play_badge}</button>'
            )
        thumbs_html = f'<div class="dmedia-thumbs" role="tablist" aria-label="트레일러 및 스크린샷">{"".join(thumbs)}</div>'

    zoom_btn = ""
    lightbox_html = ""
    if urls:
        zoom_btn = (
            f'<button type="button" class="dmedia-zoom" aria-label="스크린샷 크게 보기" '
            f'title="크게 보기"{" hidden" if has_video else ""}>&#x2922;</button>'
        )
        lb_nav = (
            '<button type="button" class="dlbox-nav prev" aria-label="이전 스크린샷">&#8249;</button>'
            '<button type="button" class="dlbox-nav next" aria-label="다음 스크린샷">&#8250;</button>'
            if len(urls) >= 2 else ""
        )
        lightbox_html = (
            f'<dialog class="dmedia-lightbox" aria-label="{esc(g["name"])} 스크린샷 확대 보기">'
            f'<div class="dlbox-inner">'
            f'<button type="button" class="dlbox-close" aria-label="닫기">&#10005;</button>'
            f'{lb_nav}<img class="dlbox-img" alt="">'
            f'<div class="dlbox-cap" aria-live="polite"></div>'
            f'</div></dialog>'
        )

    return (
        f'<div class="dmedia" data-gallery>'
        f'<div class="dmedia-stage">{stage_main}{nav_html}{zoom_btn}</div>'
        f'{thumbs_html}{lightbox_html}</div>'
    )


def _related_signature(g: dict) -> tuple[bool, bool, bool, frozenset[str]]:
    return (
        bool(g.get("korean")),
        bool(g.get("has_demo") or g.get("app_type") == "demo"),
        bool(g.get("discount_pct")),
        frozenset(x.strip() for x in (g.get("genres") or "").split(",") if x.strip()),
    )


class RelatedIndex:
    """build_related()의 전체 스캔을 정확히 동일한 결과로 가속하는 사전 인덱스.

    점수는 (korean, demo, discount_pct, genres) 4개 속성만으로 결정되고,
    같은 속성 조합 안에서는 (release_date, appid) 내림차순이 항상 동일하므로
    조합별 상위 5개(자기 자신 1개 제외 대비)만 유지하면 전수 탐색과 결과가 100% 같다.
    """

    def __init__(self, all_games: list[dict]):
        buckets: dict[tuple[bool, bool, bool, frozenset[str]], list[dict]] = {}
        for o in all_games:
            if o.get("adult"):
                continue
            buckets.setdefault(_related_signature(o), []).append(o)
        self._buckets: list[tuple[bool, bool, bool, frozenset[str], list[dict]]] = []
        for sig, lst in buckets.items():
            lst.sort(key=lambda o: (o.get("release_date") or "", o["appid"]), reverse=True)
            self._buckets.append((sig[0], sig[1], sig[2], sig[3], lst[:5]))
        self._sig_cache: dict[tuple[bool, bool, bool, frozenset[str]], list[dict]] = {}
        self._card_cache: dict[int, str] = {}

    def pick(self, g: dict) -> list[dict]:
        sig = _related_signature(g)
        top5 = self._sig_cache.get(sig)
        if top5 is None:
            g_kr, g_demo, g_disc, g_genres = sig
            best: list[tuple[int, str, int, dict]] = []
            for o_kr, o_demo, o_disc, o_genres, bucket_top in self._buckets:
                score = (
                    (1 if o_kr == g_kr else 0)
                    + (1 if o_demo == g_demo else 0)
                    + (1 if o_disc == g_disc else 0)
                )
                if g_genres and o_genres:
                    score += len(g_genres & o_genres) * 2
                if score <= 0:
                    continue
                for o in bucket_top:
                    item = (score, o.get("release_date") or "", o["appid"], o)
                    if len(best) < 5:
                        best.append(item)
                        if len(best) == 5:
                            best.sort(key=lambda x: (x[0], x[1], x[2]), reverse=True)
                    elif item[:3] > best[4][:3]:
                        best[4] = item
                        best.sort(key=lambda x: (x[0], x[1], x[2]), reverse=True)
                    else:
                        break
            if len(best) < 5:
                best.sort(key=lambda x: (x[0], x[1], x[2]), reverse=True)
            top5 = [x[3] for x in best]
            self._sig_cache[sig] = top5
        gid = g["appid"]
        return [o for o in top5 if o["appid"] != gid][:4]

    def card_html(self, o: dict) -> str:
        aid = o["appid"]
        html = self._card_cache.get(aid)
        if html is None:
            html = card(o, depth=1)
            self._card_cache[aid] = html
        return html


def build_related(g: dict, all_games: list[dict],
                  related_index: RelatedIndex | None = None) -> str:
    """현재 게임과 속성이 겹치는 추천 게임을 찾는다."""
    if related_index is not None:
        picked = related_index.pick(g)
        if not picked:
            return ""
        cards = "".join(related_index.card_html(o) for o in picked)
    else:
        g_kr = bool(g.get("korean"))
        g_genres = set(x.strip() for x in (g.get("genres") or "").split(",") if x.strip())
        g_demo = bool(g.get("has_demo") or g.get("app_type") == "demo")
        g_disc = bool(g.get("discount_pct"))

        scored = []
        for o in all_games:
            if o["appid"] == g["appid"]:
                continue
            # 상세페이지의 관련 추천도 기본 공개 목록과 같은 성인 제외 정책을 따른다.
            if o.get("adult"):
                continue

            score = 0
            if bool(o.get("korean")) == g_kr: score += 1

            o_genres = set(x.strip() for x in (o.get("genres") or "").split(",") if x.strip())
            overlap = len(g_genres & o_genres)
            score += overlap * 2

            if bool(o.get("has_demo") or o.get("app_type") == "demo") == g_demo: score += 1
            if bool(o.get("discount_pct")) == g_disc: score += 1

            if score > 0:
                scored.append((score, o.get("release_date") or "", o["appid"], o))

        if not scored:
            return ""

        scored.sort(key=lambda x: (x[0], x[1], x[2]), reverse=True)
        picked = [x[3] for x in scored[:4]]
        cards = "".join(card(o, depth=1) for o in picked)

    return f"""
<div class="panel">
  <h3>같이 볼 만한 게임</h3>
  <div class="grid" style="margin-top:12px">
    {cards}
  </div>
</div>
"""


def price_judge_summary(g: dict) -> str:
    """게임 상세 페이지 '원화 가격 추이' 패널 상단에 들어갈 정직한 가격 판단 요약."""
    if g.get("is_free") or g.get("coming_soon"):
        return ""
    curr = g.get("price_final") or 0
    if curr <= 0:
        return ""

    days = g.get("days_tracked") or 0
    low = g.get("lowest_seen") or 0
    price_last = g.get("price_last")
    atl_trust = bool(g.get("atl_trustworthy"))

    # 상태 문구 및 타일 값 결정
    if days < config.MIN_DAYS_FOR_LOW or low <= 0:
        status_msg = f"{days}일째 추적 중 · 아직 충분한 가격 이력이 쌓이지 않았습니다."
        status_cls = "pj-warn"
        diff_text = "이력 축적 중"
        diff_cls = "pj-muted"
        # 정보표·카드와 같은 기준: 최저가는 MIN_DAYS_FOR_LOW 일을 지켜본 뒤에만 보여준다.
        low_val_text = f"{config.MIN_DAYS_FOR_LOW}일 관측 후"
    elif curr <= low:
        if atl_trust:
            status_msg = f"현재 관측 기간({days}일) 중 GameDil 관측 최저가입니다."
            diff_text = "GameDil 관측 최저가"
        else:
            status_msg = f"현재 관측 기간({days}일) 중 관측 최저가입니다."
            diff_text = "관측 최저가"
        status_cls = "pj-deal"
        diff_cls = "pj-deal-text"
        low_val_text = f"{low:,}원"
    else:
        diff_amt = curr - low
        diff_pct = round((diff_amt / low) * 100)
        status_msg = f"관측 최저가보다 {diff_amt:,}원 ({diff_pct}%) 높습니다."
        status_cls = "pj-info"
        diff_text = f"+{diff_amt:,}원 (+{diff_pct}%)"
        diff_cls = "pj-up"
        low_val_text = f"{low:,}원"

    current_label = "현재가"
    if not price_is_fresh(g):
        current_label = "마지막 확인가"
        status_msg = "현재 가격은 재확인이 필요합니다."
        status_cls = "pj-warn"
    last_html = f'<span class="pj-last">마지막 관측: {esc(price_last)}</span>' if price_last else ""

    return f"""<div class="price-judge" role="region" aria-label="가격 판단 요약">
  <div class="pj-banner {status_cls}">
    <span class="pj-msg">{status_msg}</span>
    {last_html}
  </div>
  <div class="pj-tiles">
    <div class="pj-tile">
      <span class="pj-k">{current_label}</span>
      <strong class="pj-v">{curr:,}원</strong>
    </div>
    <div class="pj-tile">
      <span class="pj-k">관측 최저가</span>
      <strong class="pj-v">{low_val_text}</strong>
    </div>
    <div class="pj-tile">
      <span class="pj-k">최저가 대비</span>
      <strong class="pj-v {diff_cls}">{diff_text}</strong>
    </div>
    <div class="pj-tile">
      <span class="pj-k">관측 기간</span>
      <strong class="pj-v">{days}일</strong>
    </div>
  </div>
</div>"""


def recent_review_fact(g: dict, now: datetime | None = None) -> str | None:
    """상세 페이지 '최근 30일 평가' 칸의 HTML. 보여줄 근거가 없으면 None(행 생략).

    - 수집기가 '완전 집계'에 성공했을 때만 total/positive/computed_at 이 채워진다.
      불완전(페이지 한도·API 실패)한 시도는 수치를 남기지 않으므로 여기 오지 않는다.
    - 집계가 RECENT_REVIEW_MAX_AGE_DAYS 보다 오래됐거나, 0개이거나, 값이 모순되면 생략한다.
      (0%·0개를 꾸며내지 않는다)
    - 표본이 RECENT_REVIEW_MIN_SAMPLE 미만이면 긍정률 대신 '표본 적음'과 실제 수만 보인다.
    """
    total, pos, at = (g.get("recent_review_total"), g.get("recent_review_positive"),
                      g.get("recent_review_computed_at"))
    if total is None or pos is None or not at:
        return None
    try:
        total, pos = int(total), int(pos)
        ts = datetime.fromisoformat(str(at))
    except (TypeError, ValueError):
        return None
    if ts.tzinfo is None:
        ts = ts.replace(tzinfo=timezone.utc)
    now = now or datetime.now(timezone.utc)
    age = now - ts
    if age > timedelta(days=config.RECENT_REVIEW_MAX_AGE_DAYS) or age < timedelta(hours=-1):
        return None
    if total <= 0 or pos < 0 or pos > total:
        return None
    k = ts.astimezone(KST)
    when = f"{k.month}월 {k.day}일 집계"
    if total < config.RECENT_REVIEW_MIN_SAMPLE:
        value = f"최근 평가 표본 적음 · {total:,}개"
    else:
        value = f"긍정 {round(pos * 100 / total)}% · {total:,}개"
    note = ("최근 평가는 업데이트나 이벤트 전후로 달라질 수 있습니다. "
            "평가 변화의 원인은 판단하지 않습니다.")
    return (f'<span class="recent-review">{esc(value)}'
            f' <span style="color:var(--ink-3);font-size:12.5px">({esc(when)})</span></span>'
            f'<br><span class="recent-review-note" style="color:var(--ink-3);font-size:12.5px">'
            f'{esc(note)}</span>')


def build_detail(g: dict, all_games: list[dict], updated: str, freshness: dict | None = None, recent_drop: dict | None = None, related_index: RelatedIndex | None = None) -> str:
    upcoming = bool(g.get("coming_soon"))
    rel = str(g.get("release_text") or "").strip()
    schedule = rel or g.get("release_date") or ""
    if schedule.lower() in {"", "출시 예정", "출시예정", "발표 예정", "미정", "coming soon", "to be announced", "tba", "tbd"}:
        schedule = "출시일 미정"
    elif upcoming:
        schedule = f"출시 예정 · {schedule}"

    if g.get("is_free"):
        price_block = '<span class="big">무료</span>'
    elif g.get("price_final"):
        strike = (f'<span class="strike">{g["price_initial"]:,}원</span>'
                  if g.get("price_initial", 0) > g["price_final"] else "")
        pct = f'<span class="pct">-{g["discount_pct"]}%</span>' if g.get("discount_pct") else ""
        prefix = "" if price_is_fresh(g) else '<span class="price-note">마지막 확인가</span> '
        price_block = f'{prefix}<span class="big">{g["price_final"]:,}원</span>{strike}{pct}'
    else:
        price_block = "" if upcoming else '<span class="big">가격 미정</span>'

    note = esc(price_note(g))
    facts = []
    facts.append(("가격 정보 확인", note or "출시 가격은 Steam에서 확인"))
    if g.get("developer"):
        facts.append(("개발사", esc(g["developer"])))
    if upcoming or rel:
        facts.append(("출시", esc(schedule if upcoming else rel)))
    if g.get("genres"):
        facts.append(("장르", esc(g["genres"])))
    facts.append(("한국어", "지원" if g.get("korean") else "미지원"))
    # 0명은 표시하지 않는다. 공통 실행 앱으로 집계되는 게임처럼 '모름'일 수 있다.
    if g.get("players_current") and g.get("players_at"):
        facts.append(("Steam 동접", f'{g["players_current"]:,}명 '
                      f'({esc(player_stamp(g, "%m/%d %H:%M"))} KST 확인)'))
    if review_label(g):
        total = g.get("review_total") or g.get("review_count") or 0
        positive = g.get("review_positive_pct")
        value = review_label(g)
        if positive is not None:
            value += f" · 긍정 {positive}%"
        if total:
            value += f" ({total:,}개)"
        facts.append(("Steam 평가", esc(value)))
    elif (g.get("review_count") or 0) > 0:
        # Steam 평가 줄이 없을 때만 보여준다 — 있으면 그 안에 총수가 이미
        # 들어있어서, 여길 따로 또 보여주면 서로 다른 소스라 숫자가 어긋난다
        # (review_count=구필드/appdetails, review_total=신필드/appreviews).
        facts.append(("스팀 리뷰 수", f'{g["review_count"]:,}개'))
    # 전체 평가 바로 아래의 보조 정보. 완전 집계가 없으면 행 자체를 만들지 않는다.
    recent = recent_review_fact(g)
    if recent:
        facts.append(("최근 30일 평가", recent))
    if g.get("has_demo") or g.get("app_type") == "demo":
        demo_id = g.get("demo_appid") or g["appid"]
        facts.append(("데모", f'<a href="https://store.steampowered.com/app/{demo_id}/?cc=kr" '
                              f'target="_blank" rel="noopener" style="color:var(--brand)">'
                              f'스팀에서 데모 받기 →</a>'))
    if g.get("days_tracked"):
        d = g["days_tracked"]
        if d < config.MIN_DAYS_FOR_LOW:
            # 2일 관측으로 '2일 최저'라고 적으면 최저가 정보처럼 읽힌다.
            # 이 단계에서 정직하게 말할 수 있는 사실은 '언제부터 봤는가' 뿐이다.
            facts.append(("가격 추적 시작", f'{esc(g.get("price_first") or "—")} ({d}일째)'))
        else:
            low = f'{g["lowest_seen"]:,}원' if g.get("lowest_seen") else "—"
            label = "GameDil 관측 최저가" if g.get("atl_trustworthy") else f"추적 {d}일 최저"
            facts.append((label, low))
    fact_rows = "".join(f'<tr><th>{esc(k)}</th><td>{v}</td></tr>' for k, v in facts)

    why = "".join(f"<li>{esc(w)}</li>" for w in (g.get("why") or [])
                  if not upcoming or w not in {"한국어 지원", "아직 출시 전 — 선점 가능"})
    # 합성 점수 대신 근거를 문장으로. 숫자 하나보다 이쪽이 검증 가능하다.
    why_panel = (f"""<div class="panel">
  <h3>이 게임을 고른 이유</h3>
  <p class="sub">아래 항목은 스팀 상점 정보에서 그대로 확인한 사실입니다.
     '관측 최저가와의 차이'는 가격 이력이 충분히 쌓인 뒤에 반영합니다.</p>
  <ul class="whylist">{why}</ul>
</div>""" if why else "")

    target_panel = ""
    suggests = target_suggestions(g)
    suggest_rows = "".join(
        f'<div class="ts-row"><span class="ts-k">{esc(label)}</span><strong>{price:,}원</strong>'
        f'<button class="btn btn-s target-suggest" type="button" data-appid="{g["appid"]}" '
        f'data-price="{price}">{price:,}원을 목표가로 설정</button></div>'
        for label, price in suggests)
    if suggest_rows:
        suggest_rows = f'<div class="ts-list">{suggest_rows}</div>'
    if g.get("price_final") and not g.get("is_free"):
        target_panel = f"""<div class="panel target-panel" data-target-appid="{g['appid']}"
  data-price-date="{esc(g.get('price_last'))}" data-current-price="{g['price_final']}">
  <h3>내 목표 가격</h3>
  <p class="sub">실제 푸시 알림이 아니라 다음 방문 시 사이트에 표시됩니다. (현재 기기 브라우저에만 저장)</p>
  {suggest_rows}
  <div class="target-row">
    <input class="target-input" type="text" inputmode="numeric"
           placeholder="예: 15,000" aria-label="{esc(g['name'])} 목표 가격">
    <span>원</span>
    <button class="btn btn-p target-save" type="button">저장</button>
    <button class="btn target-del" type="button" style="display:none;" aria-label="목표가 삭제">삭제</button>
  </div>
  <p class="target-result" role="status"></p>
</div>"""

    hist = g.get("history") or []
    days = g.get("days_tracked") or 0
    if len(hist) >= 2:
        # 이력은 '가격이 바뀐 날'만 담긴다. 표에도 그렇게 적어야 오해가 없다.
        rows = "".join(
            f'<tr><td>{esc(h["on_date"])}</td><td>{h["price_final"]:,}원</td>'
            f'<td>{("-" + str(h["discount_pct"]) + "%") if h["discount_pct"] else "—"}</td></tr>'
            for h in reversed(hist))
        chart_low = (g.get("lowest_seen") or 0) if days >= config.MIN_DAYS_FOR_LOW else 0
        chart_inner = (detail_chart(hist, chart_low, g.get("price_last")) +
                       f"""<details><summary>시작 가격과 관측 기록 {len(hist)}건 보기</summary>
    <div class="tablewrap"><table><thead>
    <tr><th>관측일</th><th>가격</th><th>할인</th></tr></thead>
    <tbody>{rows}</tbody></table></div></details>""")
        sub = (f"{days}일 지켜보는 동안 {price_change_count(_series(hist, None))}번 바뀌었습니다. "
               f"가격은 다음 변동까지 유지되므로 계단으로 그립니다.")
    else:
        # 빈 그래프를 보여주는 대신 왜 비었는지 말한다
        chart_inner = ('<div class="waiting">가격 추적을 시작했습니다.<br>'
                       '가격이 한 번이라도 바뀌면 이 자리에 추이가 그려집니다.</div>')
        sub = (f"{days}일째 지켜보는 중이고, 아직 가격이 바뀌지 않았습니다."
               if days > 1 else "하루 두 번 자동으로 확인합니다.")

    recent_drop_html = ""
    if recent_drop:
        amt = recent_drop["recent_drop_amount"]
        dt = recent_drop["recent_drop_date"]
        recent_drop_html = f'<p style="color:var(--accent); font-weight:bold; margin-bottom:0.5rem; font-size:14px;">최근 {amt:,}원 인하 · {esc(dt)} 관측</p>'

    pj_summary = price_judge_summary(g)

    if len(hist) >= 2:
        chart = f"""<div class="panel">
  {recent_drop_html}
  <h3>원화 가격 추이</h3>
  {pj_summary}
  <p class="sub">{sub}</p>
  {chart_inner}
</div>"""
    else:
        # 아직 보여줄 추이가 없다. 접어두고, 열면 왜 비었는지 설명한다.
        chart = f"""<div class="panel">
  {recent_drop_html}
  <h3>원화 가격 추이</h3>
  {pj_summary}
  <details><summary>원화 가격 추이 — {esc(sub)}</summary>
  {chart_inner}
  </details>
</div>"""

    demo_available = bool(g.get("demo_appid") or g.get("app_type") == "demo")
    demo_id = g.get("demo_appid") or g["appid"]
    demo_btn = (f'<a class="btn btn-s" href="https://store.steampowered.com/app/{demo_id}/?cc=kr"'
                f' target="_blank" rel="noopener">{"데모 해보기" if upcoming else "데모 받기"}</a>'
                if (demo_available if upcoming else g.get("has_demo") or g.get("app_type") == "demo") else "")

    share_title_js = json.dumps(g['name'], ensure_ascii=False).replace('<', '\\u003c').replace('>', '\\u003e')
    share_text = g['name']
    if not price_is_fresh(g) and (g.get('is_free') or g.get('price_final')):
        share_text += " — 가격 재확인 필요"
    elif g.get('is_free'):
        share_text += " — 무료"
    elif g.get('price_final'):
        share_text += f" — {g['price_final']:,}원"
        if g.get('discount_pct'):
            share_text += f" ({g['discount_pct']}% 할인)"
    share_meta = []
    if g.get("korean"):
        share_meta.append("한국어")
    r_tot_sh = g.get("review_total") or g.get("review_count") or 0
    r_pos_sh = g.get("review_positive_pct")
    if r_tot_sh > 0 and r_pos_sh is not None:
        share_meta.append(f"긍정 {r_pos_sh}%")
    if share_meta:
        share_text += " · " + " · ".join(share_meta)
    if price_is_fresh(g) and g.get('price_final') and not g.get('is_free'):
        curr = g.get("price_final", 0)
        low = g.get("lowest_seen", 0)
        if curr <= low and low > 0 and g.get("atl_trustworthy"):
            share_text += " [GameDil 관측 최저가]"
    share_text_js = json.dumps(share_text, ensure_ascii=False).replace('<', '\\u003c').replace('>', '\\u003e')

    compare_btn = ""
    if not g.get("adult"):
        snap = {
            "appid": g["appid"],
            "name": g["name"],
            "header_image": g.get("header_image") or "",
            "price_final": g.get("price_final") or 0,
            "is_free": bool(g.get("is_free")),
            "price_note": price_note(g),
            "discount_pct": g.get("discount_pct") or 0,
            "lowest_seen": ((g.get("lowest_seen") or 0)
                            if (g.get("days_tracked") or 0) >= config.MIN_DAYS_FOR_LOW else 0),
            "recent_drop_amount": recent_drop["recent_drop_amount"] if recent_drop else 0,
            "korean": bool(g.get("korean")),
            "has_demo": bool(g.get("has_demo") or g.get("demo_appid")),
            "review_label": review_label(g),
            "review_positive_pct": g.get("review_positive_pct"),
            "review_count": g.get("review_total") or g.get("review_count") or 0,
            "players_current": (g.get("players_current") or 0) if g.get("players_at") else 0,
            "release_text": g.get("release_text") or "",
            "adult": bool(g.get("adult"))
        }
        snap_json = json.dumps(snap, ensure_ascii=False)
        compare_btn = f'<button class="btn btn-s compare-btn" data-compare-id="{g["appid"]}" data-snapshot="{esc(snap_json)}" type="button">비교함에 담기</button>'


    share_js = f"""<script>
(function(){{
  var btn = document.getElementById('shareBtn');
  if(!btn) return;
  function copyToClipboard() {{
    var og = btn.textContent;
    var fullText = {share_text_js} + "\\n" + location.href;
    if (!navigator.clipboard || !navigator.clipboard.writeText) {{
      btn.textContent = "복사 실패";
      setTimeout(function(){{ btn.textContent = og; }}, 2000);
      return;
    }}
    navigator.clipboard.writeText(fullText).then(function(){{
      btn.textContent = "복사 완료!";
      setTimeout(function(){{ btn.textContent = og; }}, 2000);
    }}).catch(function(){{
      btn.textContent = "복사 실패";
      setTimeout(function(){{ btn.textContent = og; }}, 2000);
    }});
  }}
  btn.addEventListener('click', function(){{
    if(navigator.share) {{
      navigator.share({{title: {share_title_js}, text: {share_text_js}, url: location.href}})
        .catch(function(err){{
          if (err.name !== 'AbortError') copyToClipboard();
        }});
    }} else {{
      copyToClipboard();
    }}
  }});
}})();
</script>"""

    recent_view_js = ""
    if not g.get("adult"):
        recent_view_js = f"""<script>
(function(){{
  try {{
    var KEY = 'gamedil-recently-viewed-v1';
    var raw = JSON.parse(localStorage.getItem(KEY) || '[]');
    var cur = Array.isArray(raw) ? raw : [];
    var id = {g['appid']};
    var next = [id];
    for (var i = 0; i < cur.length; i++) {{
      var n = parseInt(cur[i], 10);
      if (n > 0 && n !== id && next.indexOf(n) === -1) {{
        next.push(n);
        if (next.length >= 12) break;
      }}
    }}
    localStorage.setItem(KEY, JSON.stringify(next));
  }} catch(e) {{}}
}})();
</script>"""

    media_js = ""
    if g.get("movie_mp4") or g.get("movie_webm") or g.get("screenshots"):
        media_js = """<script>
(function(){
  var box = document.querySelector('.dmedia[data-gallery]');
  if(!box) return;
  var v = box.querySelector('video.dvid');
  var img = box.querySelector('img.dmedia-img');
  var zoomBtn = box.querySelector('.dmedia-zoom');
  var thumbs = Array.prototype.slice.call(box.querySelectorAll('.dthumb'));
  var dlg = box.querySelector('dialog.dmedia-lightbox');
  var dlgImg = dlg && dlg.querySelector('.dlbox-img');
  var dlgCap = dlg && dlg.querySelector('.dlbox-cap');
  var cur = 0;

  function setFallbackImg(el, full, thumb, label){
    if(!el) return;
    el.dataset.fb = thumb || '';
    el.alt = label || '';
    el.src = full || thumb || '';
  }
  function bindImgFallback(el){
    if(!el) return;
    el.addEventListener('error', function(){
      var fb = el.dataset.fb;
      if(fb && el.src !== fb){
        el.dataset.fb = '';
        el.src = fb;
      }
    });
  }
  bindImgFallback(img);
  bindImgFallback(dlgImg);

  function showIdx(idx){
    if(!thumbs.length) return;
    cur = (idx + thumbs.length) % thumbs.length;
    thumbs.forEach(function(b, i){
      var on = i === cur;
      b.classList.toggle('is-active', on);
      b.setAttribute('aria-selected', on ? 'true' : 'false');
    });
    var btn = thumbs[cur];
    if(btn && btn.scrollIntoView){
      try { btn.scrollIntoView({block:'nearest', inline:'nearest', behavior:'smooth'}); } catch(e){}
    }
    var kind = btn.getAttribute('data-kind');
    if(kind === 'video' && v){
      if(img) img.hidden = true;
      if(zoomBtn) zoomBtn.hidden = true;
      if(v.dataset.broken === '1'){
        if(img && v.poster){
          setFallbackImg(img, v.poster, '', btn.getAttribute('aria-label') || '대표 이미지');
          img.hidden = false;
        }
      } else {
        v.hidden = false;
      }
    } else if(img){
      if(v){ try { v.pause(); } catch(e){} v.hidden = true; }
      setFallbackImg(img, btn.getAttribute('data-full'), btn.getAttribute('data-thumb'), btn.getAttribute('aria-label'));
      img.hidden = false;
      if(zoomBtn) zoomBtn.hidden = false;
    }
  }

  thumbs.forEach(function(btn, i){
    btn.addEventListener('click', function(){ showIdx(i); });
  });
  var prevBtn = box.querySelector('.dmedia-nav.prev');
  var nextBtn = box.querySelector('.dmedia-nav.next');
  if(prevBtn) prevBtn.addEventListener('click', function(){ showIdx(cur - 1); });
  if(nextBtn) nextBtn.addEventListener('click', function(){ showIdx(cur + 1); });

  var shotBtns = thumbs.filter(function(b){ return b.getAttribute('data-kind') === 'image'; });
  function syncLightbox(sIdx){
    if(!dlg || !dlgImg || !shotBtns.length) return;
    var i = (sIdx + shotBtns.length) % shotBtns.length;
    var b = shotBtns[i];
    dlg.dataset.shotIdx = String(i);
    setFallbackImg(dlgImg, b.getAttribute('data-full'), b.getAttribute('data-thumb'), b.getAttribute('aria-label'));
    if(dlgCap) dlgCap.textContent = (i + 1) + ' / ' + shotBtns.length;
    var mainIdx = thumbs.indexOf(b);
    if(mainIdx >= 0 && mainIdx !== cur) showIdx(mainIdx);
  }
  function openLightbox(){
    if(!dlg || !dlg.showModal) return;
    if(!shotBtns.length && img && img.src){
      setFallbackImg(dlgImg, img.src, img.dataset.fb || '', img.alt);
      if(dlgCap) dlgCap.textContent = '1 / 1';
      dlg.showModal();
      return;
    }
    if(!shotBtns.length) return;
    var activeBtn = thumbs[cur];
    var sIdx = activeBtn ? shotBtns.indexOf(activeBtn) : 0;
    if(sIdx < 0) sIdx = 0;
    syncLightbox(sIdx);
    dlg.showModal();
  }
  if(zoomBtn) zoomBtn.addEventListener('click', openLightbox);
  if(img) img.addEventListener('click', openLightbox);
  if(dlg){
    var closeBtn = dlg.querySelector('.dlbox-close');
    var dPrev = dlg.querySelector('.dlbox-nav.prev');
    var dNext = dlg.querySelector('.dlbox-nav.next');
    if(closeBtn) closeBtn.addEventListener('click', function(){ dlg.close(); });
    if(dPrev) dPrev.addEventListener('click', function(){ syncLightbox((parseInt(dlg.dataset.shotIdx||'0',10)||0) - 1); });
    if(dNext) dNext.addEventListener('click', function(){ syncLightbox((parseInt(dlg.dataset.shotIdx||'0',10)||0) + 1); });
    dlg.addEventListener('click', function(e){ if(e.target === dlg) dlg.close(); });
    dlg.addEventListener('keydown', function(e){
      if(shotBtns.length < 2) return;
      if(e.key === 'ArrowLeft'){ e.preventDefault(); syncLightbox((parseInt(dlg.dataset.shotIdx||'0',10)||0) - 1); }
      else if(e.key === 'ArrowRight'){ e.preventDefault(); syncLightbox((parseInt(dlg.dataset.shotIdx||'0',10)||0) + 1); }
    });
  }

  if(v){
    var hlsUrl = v.getAttribute('data-hls');
    function markBroken(){
      v.dataset.broken = '1';
      v.hidden = true;
      var activeKind = thumbs[cur] ? thumbs[cur].getAttribute('data-kind') : 'video';
      if(activeKind === 'video' && img && v.poster){
        setFallbackImg(img, v.poster, '', v.getAttribute('aria-label') || '대표 이미지');
        img.hidden = false;
      }
    }
    v.addEventListener('error', function(e){
      if(hlsUrl && e.target !== v) return;
      markBroken();
    }, true);
    if(hlsUrl){
      if(v.canPlayType('application/vnd.apple.mpegurl')){
        v.src = hlsUrl;
      } else {
        var s = document.createElement('script');
        s.src = 'https://cdn.jsdelivr.net/npm/hls.js@1/dist/hls.light.min.js';
        s.onload = function(){
          if(window.Hls && Hls.isSupported()){
            var hls = new Hls();
            hls.on(Hls.Events.ERROR, function(_, d){ if(d && d.fatal) markBroken(); });
            hls.loadSource(hlsUrl);
            hls.attachMedia(v);
          }
        };
        document.head.appendChild(s);
      }
    }
  }
})();
</script>"""

    verdict_pills = []
    curr_p = g.get("price_final") or 0
    low_p = g.get("lowest_seen") or 0
    days_tr = g.get("days_tracked") or 0
    if (price_is_fresh(g) and not g.get("is_free") and not g.get("coming_soon")
            and curr_p > 0 and low_p > 0 and days_tr >= config.MIN_DAYS_FOR_LOW):
        low_label = f"{days_tr}일 관측 최저 {low_p:,}원"
        if curr_p <= low_p:
            verdict_pills.append(f'<span class="dv-pill dv-deal">{days_tr}일 관측 최저가와 같음</span>')
        else:
            diff_v = curr_p - low_p
            verdict_pills.append(f'<span class="dv-pill">{low_label}보다 {diff_v:,}원 높음</span>')
    if not upcoming and g.get("korean"):
        verdict_pills.append('<span class="dv-pill dv-brand">🇰🇷 한국어 공식 지원</span>')
    r_tot_v = g.get("review_total") or g.get("review_count") or 0
    r_pos_v = g.get("review_positive_pct")
    if r_tot_v > 0 and r_pos_v is not None:
        verdict_pills.append(f'<span class="dv-pill">👍 긍정 {r_pos_v}% ({r_tot_v:,}개)</span>')
    elif r_tot_v > 0:
        verdict_pills.append(f'<span class="dv-pill">💬 스팀 리뷰 {r_tot_v:,}개</span>')
    verdict_strip_html = (
        f'<div class="dhero-verdict" role="group" aria-label="핵심 구매 판단 요약">{"".join(verdict_pills)}</div>'
        if verdict_pills else ""
    )

    # 모바일은 구매 정보가 미디어보다 위라 첫 화면에 게임 그림이 없다. 제목 옆 작은 표지로 보완한다.
    head_thumb = (f'<img class="dhead-thumb" src="{esc(g["header_image"])}" alt="" '
                  f'width="460" height="215" decoding="async">' if g.get("header_image") else "")
    name_heading = f"<h1>{esc(g['name'])}</h1>"
    description = esc(g.get("description"))
    desc_after_actions = f'<p class="desc">{description}</p>'
    full_description = ""
    intro_html = ""
    wish_label = "찜 목록"
    wish_text = "♡ 찜하기"
    wish_attrs = 'data-wish-text="1"'
    price_html = f'<div class="price-now">{price_block}</div><p class="price-note sec-note">{note}</p>' if price_block else ""
    if price_html and suggests:
        # 이미 모은 기록을 바로 쓰게: 가격 바로 아래에 한 번 누르면 목표가가 되는 제안 하나.
        s_label, s_price = suggests[0]
        price_html += (f'<p class="target-hint">{esc(s_label)} <strong>{s_price:,}원</strong> '
                       f'<button class="target-suggest ts-inline" type="button" data-appid="{g["appid"]}" '
                       f'data-price="{s_price}">목표가로 설정</button>'
                       f'<span class="ts-where">이 기기의 찜 목록에 저장</span></p>')
    chips = chips_for(g)
    if upcoming:
        language = "한국어 지원" if g.get("korean") else "한국어 미지원"
        adult = ' · <span class="t adult">성인</span>' if g.get("adult") else ""
        name_heading = f'<div class="dhead-title">{name_heading}<p class="dhead-meta">{esc(schedule)} · {language}{adult}</p></div>'
        source = " ".join(str(g.get("description") or "").split())
        if source:
            first_sentence = re.match(r"^.{1,140}?[.!?。！？](?=\s|$)", source)
            end = first_sentence.end() if first_sentence else len(source)
            truncated = end > 140
            if truncated:
                end = source.rfind(" ", 0, 141)
                if end <= 0:
                    end = 140
            intro_html = f'<p class="dhero-intro">{esc(source[:end])}{"…" if truncated else ""}</p>'
            rest = description if truncated else esc(source[end:].strip())
            if rest:
                full_description = f'<div class="panel"><h3>게임 소개</h3><p class="desc">{rest}</p></div>'
        desc_after_actions = ""
        wish_label = "GameDil 찜 목록"
        wish_text = "♡ GameDil에 찜하기"
        wish_attrs = f'data-wish-text="{wish_text}" data-wish-list-name="{wish_label}"'
        chips = ""
        if not hist:
            chart = ""
    body = f"""
<a class="back" data-list-return href="./../index.html">← 목록으로</a>
{LIST_RETURN_DETAIL_JS}
<div class="dhero detail-hero">
  <div class="detail-buy-info">
    <div class="dhead">{head_thumb}{name_heading}</div>
    {chips}
    {intro_html}
    {price_html}
    {verdict_strip_html}
    <div class="buyrow">
      <a class="btn btn-p" href="https://store.steampowered.com/app/{g['appid']}/?cc=kr"
         target="_blank" rel="noopener">스팀 상점에서 보기</a>
      {demo_btn}
      <button class="btn btn-s wish-btn" type="button" data-wish-id="{g['appid']}" {wish_attrs} aria-pressed="false" aria-label="{wish_label}에 추가">{wish_text}</button>
      <button class="btn btn-s share-btn" id="shareBtn" type="button" aria-label="공유">공유</button>
      {compare_btn}
    </div>
    {desc_after_actions}
  </div>
  {media_main(g)}
</div>
{share_js}

{full_description}

{why_panel}

<div class="panel">
  <h3>정보</h3>
  <div class="tablewrap"><table>{fact_rows}</table></div>
</div>

{target_panel}

{chart}

{build_related(g, all_games, related_index=related_index)}
{recent_view_js}
{media_js}
"""
    # 제목에 가격을 넣으면 검색결과에서 클릭할 이유가 생긴다.
    # 확인한 지 오래된 가격은 제목에 쓰지 않는다(예전엔 '가격 재확인 필요'라고 적었지만 검색
    # 결과에서 클릭을 깎아서 뺐다. 본문의 확인일·'오래된 정보' 안내는 그대로다).
    is_demo_app = g.get("app_type") == "demo"
    if is_demo_app and not g.get("coming_soon"):
        pt = f'{g["name"]} — 무료 데모'          # 데모는 판매하지 않으므로 가격 확인과 무관하다
    elif not price_is_fresh(g) and (g.get("is_free") or g.get("price_final")):
        pt = g["name"]
    elif g.get("is_free"):
        pt = f'{g["name"]} — 무료'
    elif g.get("price_final"):
        pt = f'{g["name"]} — {g["price_final"]:,}원'
        if g.get("discount_pct"):
            pt += f' ({g["discount_pct"]}% 할인)'
    else:
        pt = f'{g["name"]} — 출시예정' if g.get("coming_soon") else g["name"]
    # 네이버 유입 대부분이 게임 이름 검색으로 들어온 신작·출시예정 상세다.
    # 검색자가 찾는 출시일·한국어·데모 여부를 제목에서 바로 보이게 한다.
    rel_fact = (f"출시일 {rel}" if any(ch.isdigit() for ch in rel) else "출시 예정") if g.get("coming_soon") else ""
    if rel_fact:
        pt = f'{g["name"]} — {rel_fact}'
    title_facts = [x for x in (
        "한국어 지원" if g.get("korean") else "",
        "" if (is_demo_app and not g.get("coming_soon")) else
        "데모" if (g.get("has_demo") or is_demo_app) else "") if x]
    if title_facts:
        pt += (" · " if " — " in pt else " — ") + " · ".join(title_facts)

    bits = []
    if price_is_fresh(g) and g.get("price_final") and not g.get("is_free"):
        curr = g.get("price_final", 0)
        low = g.get("lowest_seen", 0)
        if curr <= low and low > 0 and g.get("atl_trustworthy"):
            bits.append(f"GameDil 관측 최저가 {curr:,}원")
    r_tot_meta = g.get("review_total") or g.get("review_count") or 0
    r_pos_meta = g.get("review_positive_pct")
    if r_tot_meta > 0 and r_pos_meta is not None:
        bits.append(f"긍정 평가 {r_pos_meta}%")
    if g.get("korean"):
        bits.append("한국어 지원")
    if g.get("has_demo") or g.get("app_type") == "demo":
        bits.append("데모 있음")
    if rel_fact:
        bits.append(rel_fact)
    elif rel:
        bits.append(f'{rel} 출시')
    genre = main_genre(g)
    if genre:
        bits.append(genre)
    about = " ".join(str(g.get("description") or "").split())
    if len(about) > 90:
        about = about[:89].rstrip() + "…"
    d = (f'{g["name"]}: {about} ' if about else f'{g["name"]} ') + " · ".join(bits + ["스팀 원화 가격·할인 이력"])

    schema = {
        "@context": "https://schema.org",
        "@type": "VideoGame",
        "name": g["name"],
        "url": f"https://store.steampowered.com/app/{g['appid']}/"
    }
    if g.get("header_image"):
        schema["image"] = g["header_image"]

    if price_is_fresh(g) and not g.get("coming_soon") and g.get("is_free"):
        schema["offers"] = {
            "@type": "Offer",
            "priceCurrency": "KRW",
            "price": 0
        }
    elif price_is_fresh(g) and not g.get("coming_soon") and (g.get("price_final") or 0) > 0:
        schema["offers"] = {
            "@type": "Offer",
            "priceCurrency": "KRW",
            "price": g["price_final"]
        }
        if g.get("discount_pct"):
            schema["offers"]["discount"] = g["discount_pct"]

    r_total = g.get("review_total") or g.get("review_count") or 0
    r_pos = g.get("review_positive_pct")
    if r_total > 0 and r_pos is not None:
        schema["aggregateRating"] = {
            "@type": "AggregateRating",
            "ratingValue": r_pos,
            "bestRating": 100,
            "ratingCount": r_total
        }

    _schema_json = (json.dumps(schema, ensure_ascii=False, indent=2)
                    .replace('<', '\\u003c').replace('>', '\\u003e'))
    extra_head = f'<script type="application/ld+json">\n{_schema_json}\n</script>'

    return page(pt.strip(), body, updated, canonical=f"game/{g['appid']}.html",
                og_image=(g.get("header_image") or ""), desc=d, depth=1,
                freshness=freshness, extra_head=extra_head)


# ---------------------------------------------------------------- 랜딩(검색 유입용)

# 우리 데이터만 정직하게 답할 수 있는 질문들.
# '스팀 최저가' 같은 거대 키워드는 선행 6개를 이길 수 없어서 쓰지 않는다.
LANDINGS = [
    dict(slug="indie-games",
         title="스팀 인디게임 추천 — 한국어로 즐기는 평가 좋은 게임",
         h1="인디게임 추천",
         desc="한국어를 지원하는 스팀 인디게임 중 전체 리뷰 50개 이상, 긍정률 80% 이상인 출시작을 모았습니다. 가격과 할인, 데모 여부를 함께 확인하세요.",
         note="Steam 상점의 ‘인디’ 장르 분류 기준입니다. 한국어 지원·출시 완료·전체 리뷰 50개 이상·긍정률 80% 이상인 게임을 자동으로 선별하고, "
              "GameDil이 고른 인디게임을 함께 보여줍니다. "
              "기본 추천순은 한국어·데모·할인·평가 등을 반영한 GameDil 점수 기준이며, 직접 플레이한 후기는 아닙니다.",
         pick=is_indie_recommendation,
         sort=lambda g: (-(g.get("score") or 0), -(g.get("review_total") or 0),
                         g.get("name") or "", g["appid"])),
    # 제목·설명은 '자동완성이 실제로 제안하는 표현'만 쓴다 (2026-08-29 실측).
    #   수요 있음: 스팀 한국어 게임 / 스팀 한국어 지원 / 스팀 신작(추천) /
    #             스팀 출시예정(게임) / 스팀 데모 추천 / 스팀 무료 데모 / 스팀 1만원 이하 게임
    #   수요 없음: "스팀 한국어 데모"  ← 두 수식어를 겹친 조합만 죽었다.
    #             사람들은 속성을 하나씩 검색한다.
    # 그래서 제목은 단일 축 표현을 앞세우고, '한국어'는 부제·본문에서 말한다.
    #
    # slug 는 절대 바꾸지 않는다 — 바꾸면 쌓인 링크와 검색 순위가 날아간다.
    # (그래서 korean-demo 라는 이름은 유지하되 제목만 고친다)
    dict(slug="korean-games",
         title="스팀 한국어 지원 게임 — 한국어로 할 수 있는 것 모음",
         h1="한국어 지원 게임",
         desc="한국어를 지원하는 스팀 게임을 매일 두 번 자동으로 모읍니다. "
              "원화 가격과 데모 여부를 함께 봅니다.",
         note="이 사이트가 추적 중인 게임 중 한국어를 지원하는 것 전부입니다. "
              "기본 정렬은 리뷰 많은 순입니다.",
         pick=lambda g: g.get("korean"),
         sort=lambda g: -(g.get("review_count") or 0)),
    dict(slug="korean-demo",
         title="스팀 무료 데모 추천 — 지금 받아서 해볼 수 있는 게임",
         h1="무료 데모 추천",
         desc="사기 전에 무료로 해볼 수 있는 스팀 데모 목록. 한국어를 지원하는 것만 골랐습니다.",
         note="전부 한국어를 지원합니다. 기본 정렬은 리뷰 많은 순입니다.",
         pick=lambda g: g.get("korean") and demo_playable(g),
         sort=lambda g: -(g.get("review_count") or 0)),
    dict(slug="korean-new",
         title="스팀 신작 추천 — 최근 나온 게임",
         h1="새로 나온 게임",
         desc="최근 스팀에 출시된 게임을 매일 갱신합니다. 한국어를 지원하는 것만 골랐습니다.",
         note=f"출시일 기준 최근 {config.NEW_RELEASE_DAYS}일 이내의 한국어 지원 본편입니다. 기본 정렬은 최근 출시일 순입니다.",
         pick=lambda g: g.get("korean") and store.is_new_release(g),
         sort=lambda g: (g.get("release_date") or "", g.get("name") or ""), rev=True),
    dict(slug="korean-soon",
         title="스팀 출시예정 게임 — 곧 나오는 것",
         h1="곧 나오는 게임",
         desc="출시일이 정해졌거나 다가오는 기대작 모음. 전부 한국어를 지원합니다.",
         note="전부 한국어를 지원합니다. 기본 정렬은 출시일 순이며 일정 미정은 뒤에 표시됩니다.",
         pick=lambda g: g.get("korean") and store.is_upcoming_release(g),
         sort=lambda g: (store.upcoming_release_date(g) or date.max, g.get("name") or "")),
    dict(slug="under-10000",
         title="스팀 1만원 이하 게임 — 지금 싼 게임",
         h1="1만원 이하 게임",
         desc="현재 스팀 원화 판매가 기준 1만원 아래인 한국어 지원 게임을 찾습니다.",
         note="현재 판매가 1만원 이하이며, 한국어를 지원하는 게임입니다. 최근 2일 안에 가격을 확인한 게임만 보여줍니다. 기본 정렬은 추천순입니다.",
         pick=lambda g: bool(g.get("korean") and g.get("price_final") and g["price_final"] > 0
                             and g["price_final"] <= 10000 and price_is_fresh(g)),
         sort=lambda g: -(g.get("score") or 0)),
    dict(slug="recent-drops",
         title="스팀 최근 가격 인하 게임 — 최근 7일 가격이 내려간 것",
         h1="최근 가격 인하 게임",
         desc="최근 7일간 이 사이트가 관측한 가격 변동 기준입니다. 최대 120개까지만 보여줍니다.",
         note="기본 정렬은 가격 인하폭 및 할인율이 큰 순서입니다. (데이터가 많으면 최대 120개 표시)",
         pick=lambda g: True,
         sort=lambda g: 0),
    # 홈 '지금 눈여겨볼 할인'은 평가 기준을 통과한 일부이고, 이 페이지는 확인된 할인 전부다.
    # (70% 이상만 받던 때는 최신 가격 기준으로 0~7개라 '전체 보기'가 비어 있었다.)
    dict(slug="hot-deals",
         title="스팀 게임 핫딜 — 지금 할인 중인 한국어 지원 게임",
         h1="지금 할인 중인 게임",
         desc="스팀에서 지금 할인 중인 한국어 지원 게임 전체 목록. 최근 2일 안에 확인한 원화 가격만 보여줍니다.",
         note="최근 2일 안에 가격을 확인한, 할인 중인 한국어 지원 게임 전부입니다. "
              "홈의 ‘지금 눈여겨볼 할인’은 이 중 평가 기준을 통과한 게임입니다. 기본 정렬은 할인율과 리뷰 많은 순입니다.",
         pick=lambda g: bool(g.get("korean") and (g.get("discount_pct") or 0) > 0
                             and price_is_fresh(g)),
         sort=lambda g: (-(g.get("discount_pct") or 0), -(g.get("review_total") or g.get("review_count") or 0))),
    dict(slug="popular-games",
         title="스팀 인기 게임 — 동시 접속자 수 순위",
         h1="많이 플레이 중인 스팀 게임",
         desc="최근 24시간 안에 Steam에서 확인한 동시 접속자 수가 있는 한국어 지원 게임 목록입니다.",
         note="최근 24시간 안에 확인한 Steam 동접(전 세계)만 표시합니다. 카드에 게임별 확인 시각을 적습니다.",
         pick=lambda g: bool(g.get("korean") and (g.get("players_current") or 0) > 0
                            and g.get("players_at") and not g.get("coming_soon")),
         sort=lambda g: (-(g.get("players_current") or 0), -(g.get("review_count") or 0))),
]


LANDING_PAGE_SIZE = 48
# 출시예정(약 3MB)·1만원 이하(약 2MB)도 한 장에 다 그리면 휴대폰에서 무겁다(2026-12-03 실측).
PAGED_LANDINGS = {"korean-games", "korean-demo", "korean-soon", "under-10000"}


def landing_items(spec: dict, games: list[dict]) -> list[dict]:
    items = sorted([g for g in games if not g.get("adult") and spec["pick"](g)],
                   key=spec["sort"], reverse=spec.get("rev", False))
    if spec["slug"] == "indie-games":
        items = with_indie_picks(items, [g for g in games if not g.get("adult")])
    return items


def landing_path(slug: str, number: int) -> str:
    return f"{slug}.html" if number == 1 else f"{slug}-{number}.html"


def build_landing(spec: dict, games: list[dict], updated: str, freshness: dict | None = None) -> str:
    items = landing_items(spec, games)
    first_page = items[:LANDING_PAGE_SIZE] if spec["slug"] in PAGED_LANDINGS else items
    return render_landing(spec, first_page, updated, freshness, number=1, total=len(items))


def render_landing(spec, items, updated, freshness, *, number, total):
    slug = spec["slug"]
    pages = (total + LANDING_PAGE_SIZE - 1) // LANDING_PAGE_SIZE if slug in PAGED_LANDINGS else 1
    pager = ""
    if pages > 1:
        prev = (f'<a class="btn btn-s" rel="prev" href="{landing_path(slug, number - 1)}">← 이전</a>'
                if number > 1 else "")
        nxt = (f'<a class="btn btn-s" rel="next" href="{landing_path(slug, number + 1)}">다음 →</a>'
               if number < pages else "")
        pager = (f'<nav class="presets" data-page="{number}" aria-label="목록 페이지">'
                 f'{prev}<span>{number} / {pages} 페이지</span>{nxt}</nav>')
    show_schedule = spec["slug"] == "korean-soon"
    grid = ('<div class="grid">' + "".join(
                card(g, release_schedule=(g["release_date"] if store.upcoming_release_date(g) else "미정")
                     if show_schedule else "") for g in items) + "</div>"
            if items else
            '<div class="grid"><div class="none">'
            '아직 조건에 맞는 게임이 수집되지 않았습니다. 다음 갱신에서 채워집니다.'
            '</div></div>')
    demo_msg = ("가격·할인은 본편 기준이며 데모는 무료입니다" if spec["slug"] == "korean-demo" else "")
    is_deals = spec["slug"] == "hot-deals"
    rating_label = "긍정률순" if is_deals else "평가 좋은 순"
    quick_filters = """
    <div class="deal-filters" role="group" aria-label="할인 게임 필터">
      <label class="sw"><input type="checkbox" data-filter="budget"> 1만원 이하</label>
      <label class="sw"><input type="checkbox" data-filter="low"> 관측 최저가</label>
      <label class="sw"><input type="checkbox" data-filter="demo"> 데모 있음</label>
      <label class="sw"><input type="checkbox" data-filter="reviews"> 리뷰 100개 이상</label>
    </div>""" if is_deals else ""
    no_matches = ('<p class="none" id="dealNoMatches" hidden>조건에 맞는 게임이 없습니다. '
                  '필터를 풀어서 다시 찾아보세요.</p>' if is_deals else "")
    body = f"""
<section id="top">
  <div class="sec-head"><h1>{esc(spec['h1'])}</h1>
    <span class="cnt" aria-live="polite">{total}개</span>
    <a class="more" href="./index.html">홈으로 돌아가기 →</a></div>
  <p class="sec-note">{esc(spec['note'])}</p>
  <div class="tools" style="margin-bottom: 16px;">
    <select id="lsort" aria-label="정렬 기준">
      <option value="default">기본순</option>
      <option value="pos">{rating_label}</option>
      <option value="rev">리뷰 많은 순</option>
      <option value="cheap">낮은 가격순</option>
      <option value="exp">높은 가격순</option>
      <option value="off">할인율순</option>
      <option value="name">이름순</option>
    </select>{quick_filters}
  </div>
  <div class="presets" aria-live="polite" id="lsortMsg" style="margin-bottom:12px; font-size:13px; color:var(--ink-2); display:{'block' if demo_msg else 'none'};">{demo_msg}</div>
  {grid}
  {no_matches}
  {pager}
</section>
<script>
(function() {{
  var grid = document.querySelector('#top > .grid');
  var sel = document.getElementById('lsort');
  var msg = document.getElementById('lsortMsg');
  if (!grid || !sel) return;
  var cards = Array.prototype.slice.call(grid.querySelectorAll('.card'));
  var filters = Array.from(document.querySelectorAll('.deal-filters input'));
  var count = document.querySelector('#top .cnt');
  var noMatches = document.getElementById('dealNoMatches');
  cards.forEach(function(c, i) {{ c.dataset.idx = i; }});

  function updateQuery(values) {{
    if (!window.history || !window.URLSearchParams) return;
    var params = new URLSearchParams(location.search);
    Object.keys(values).forEach(function(k) {{
      if (values[k]) params.set(k, values[k]); else params.delete(k);
    }});
    var qs = params.toString();
    history.replaceState(history.state, '', qs ? '?' + qs + location.hash : location.pathname + location.hash);
  }}

  var pager = document.querySelector('nav[data-page]');
  var orderedRows;
  var version = 0;
  {CREATE_CARD_JS if pages > 1 else ""}

  var demoMsg = "{demo_msg}";
  function compareRows(a, b, s) {{
    if (s === 'default') return Number(a.idx) - Number(b.idx);
    if (s === 'pos') {{
      const diff = Number(b.pos ?? b.r_pct ?? -1) - Number(a.pos ?? a.r_pct ?? -1);
      if (diff) return diff;
    }}
    if (s === 'pos' || s === 'rev') {{
      const diff = Number(b.rev ?? b.r_tot) - Number(a.rev ?? a.r_tot);
      if (diff) return diff;
    }}
    if (s === 'cheap' || s === 'exp') {{
      const price = r => Number(r.price) > 0 || Number(r.free) === 1 ? Number(r.price) : null;
      const pa = price(a), pb = price(b);
      if (pa === null && pb !== null) return 1;
      if (pb === null && pa !== null) return -1;
      if (pa !== pb) return s === 'cheap' ? pa - pb : pb - pa;
    }}
    if (s === 'off' && Number(a.off) !== Number(b.off)) return Number(b.off) - Number(a.off);
    return a.n.localeCompare(b.n, 'ko') || Number(a.wish ?? a.appid) - Number(b.wish ?? b.appid);
  }}

  async function apply(skipHistory) {{
    var s = sel.value;
    var active = {{}};
    var query = {{sort: s === 'default' ? '' : s}};
    filters.forEach(function(input) {{
      active[input.dataset.filter] = input.checked;
      query[input.dataset.filter] = input.checked ? '1' : '';
    }});
    if (!skipHistory) updateQuery(query);
    if (pager) {{
      const request = ++version;
      pager.querySelectorAll('a').forEach(link => {{ link.search = location.search; }});
      if (s !== 'default') {{
        msg.textContent = '전체 목록을 정렬하는 중입니다.';
        msg.style.display = 'block';
        try {{
          if (!orderedRows) orderedRows = fetch('assets/{slug}-sort.json').then(response => {{
            if (!response.ok) throw new Error('목록 로드 실패');
            return response.json();
          }});
          const rows = await orderedRows;
          if (request !== version) return;
          const start = (Number(pager.dataset.page) - 1) * {LANDING_PAGE_SIZE};
          const sorted = rows.slice().sort((a, b) => compareRows(a, b, s));
          grid.replaceChildren(...sorted.slice(start, start + {LANDING_PAGE_SIZE}).map(createCard));
          if (window.steamWishlist) window.steamWishlist.paint();
        }} catch (error) {{
          if (request !== version) return;
          orderedRows = null;
          sel.value = 'default';
          updateQuery({{sort: ''}});
          grid.replaceChildren(...cards);
          pager.querySelectorAll('a').forEach(link => {{ link.search = location.search; }});
          msg.textContent = '전체 정렬을 불러오지 못해 기본순으로 표시합니다. 다시 선택해 주세요.';
          return;
        }}
      }} else {{
        grid.replaceChildren(...cards);
      }}
    }} else {{
      cards.sort((a, b) => compareRows(a.dataset, b.dataset, s));
      var visible = 0;
      cards.forEach(function(c) {{
        if (filters.length) {{
          var price = Number(c.dataset.price);
          c.hidden = (active.budget && !(price > 0 && price <= 10000))
            || (active.low && (c.dataset.atl !== '1' || c.dataset.soon === '1' || price <= 0))
            || (active.demo && c.dataset.demo !== '1')
            || (active.reviews && Number(c.dataset.rev) < 100);
          if (!c.hidden) visible++;
        }}
        grid.appendChild(c);
      }});
      if (filters.length) {{
        count.textContent = visible + '개';
        noMatches.hidden = !cards.length || visible > 0;
      }}

    }}

    var txt = demoMsg;
    if (s === 'pos') txt = (txt ? txt + ' / ' : '') + '긍정률 기준, 동률은 리뷰 수';
    msg.textContent = txt;
    msg.style.display = txt ? 'block' : 'none';
  }}

  sel.addEventListener('change', function() {{
    if (pager && Number(pager.dataset.page) > 1) {{
      const url = new URL(location.href);
      url.pathname = url.pathname.replace(/[^/]+$/, '{slug}.html');
      if (sel.value === 'default') url.searchParams.delete('sort');
      else url.searchParams.set('sort', sel.value);
      location.assign(url);
    }} else apply(false);
  }});
  filters.forEach(function(input) {{
    input.addEventListener('change', function() {{ apply(false); }});
  }});

  window.syncURL = function() {{
    if (!window.URLSearchParams) return;
    var params = new URLSearchParams(location.search);
    filters.forEach(function(input) {{
      input.checked = params.get(input.dataset.filter) === '1';
    }});
    var p = params.get('sort');
    if (p) {{
      var opts = Array.from(sel.options).map(function(o) {{ return o.value; }});
      if (opts.indexOf(p) !== -1) {{
        sel.value = p;
      }} else {{
        sel.value = 'default';
        updateQuery({{sort: ''}});
      }}
    }} else {{
      sel.value = 'default';
    }}
    return apply(true);
  }};

  window.addEventListener('popstate', window.syncURL);
  const firstRender = window.syncURL();
  window.addEventListener('pageshow', async function(event) {{
    await firstRender;
    var nav = performance.getEntriesByType && performance.getEntriesByType('navigation')[0];
    if ((event.persisted || (nav && nav.type === 'back_forward')) &&
        history.state && typeof history.state.gdListY === 'number') {{
      var state = Object.assign({{}}, history.state);
      window.scrollTo(0, state.gdListY);
      delete state.gdListY;
      history.replaceState(state, '');
    }}
  }});
}})();
</script>
{LIST_RETURN_SOURCE_JS}
"""
    schema = {
        "@context": "https://schema.org",
        "@type": "WebSite",
        "name": "GameDil",
        "url": abs_url("/"),
        "potentialAction": {
            "@type": "SearchAction",
            "target": abs_url("/") + "?q={search_term_string}",
            "query-input": "required name=search_term_string"
        }
    }
    _schema_json = (json.dumps(schema, ensure_ascii=False, indent=2)
                    .replace('<', '\\u003c').replace('>', '\\u003e'))
    extra_head = f'<script type="application/ld+json">\n{_schema_json}\n</script>'
    title = spec["title"] if number == 1 else f'{spec["title"]} · {number}페이지'
    return page(title, body, updated,
                canonical=landing_path(slug, number), desc=spec["desc"],
                og_image=(items[0].get("header_image") if items else ""),
                freshness=freshness,
                extra_head=extra_head)


def content_lastmod(g: dict) -> str | None:
    """상세 페이지 내용이 실제로 바뀐 마지막 날(YYYY-MM-DD). 근거가 없으면 None.

    가격 행은 변동 때만 쌓이므로 두 번째 행부터가 '가격이 바뀐 날'이다.
    첫 행은 관측을 시작한 날일 뿐이라 변경일로 쓰지 않는다."""
    history = g.get("history") or []
    dates = [g.get("content_changed_at") or "",
             history[-1]["on_date"] if len(history) > 1 else ""]
    return max(dates) or None


def build_sitemap(paths: list[str], updated: str, lastmods: dict | None = None) -> str:
    if not config.SITE_URL:
        # 절대 URL 없이는 유효한 사이트맵을 만들 수 없다. 빈 파일보다 낫게 표시만 남긴다.
        return '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"></urlset>\n'
    # lastmod 는 변경일을 아는 페이지에만 넣는다. 빌드 날짜로 채우면 검색엔진이 믿지 않는다.
    lastmods = lastmods or {}
    urls = "".join(
        f"  <url><loc>{esc(abs_url('/' if p == 'index.html' else p))}</loc>"
        f"{'<lastmod>' + esc(lastmods[p]) + '</lastmod>' if lastmods.get(p) else ''}"
        f"<changefreq>daily</changefreq>"
        f"<priority>{'1.0' if p == 'index.html' else ('0.8' if '/' not in p else '0.6')}</priority>"
        f"</url>\n" for p in paths)
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
            f"{urls}</urlset>\n")


def build_llms(games: list[dict], freebies: dict | None = None) -> str:
    public = [g for g in games if not g.get("adult")]
    korean = sum(1 for g in public if g.get("korean"))
    links = "\n".join(
        f"- [{spec['title']}]({abs_url(spec['slug'] + '.html')})"
        for spec in LANDINGS
    )
    return f"""# GameDil

GameDil은 Steam 게임의 원화 가격, 할인, 한국어 지원, 평가와 무료 데모 정보를 모아
게임 선택을 돕는 사이트입니다. 가격 이력은 GameDil이 관측한 기간을 기준으로 합니다.
에픽게임즈·Steam(-100%)·GOG 기간 한정 무료 배포 정보도 별도 페이지에서 안내합니다.

## 수록 범위

빌드 시점 DB 기준 성인 분류를 제외한 Steam 항목 {len(public):,}개,
그중 한국어 지원 항목 {korean:,}개를 수록합니다. 목록별 선정 조건에 따라 표시 수는 다릅니다.

## 주요 페이지

- [홈]({abs_url('/')})
- [무료 배포 게임 (에픽게임즈·Steam·GOG)]({abs_url('free-games.html')})
{links}

## 데이터 출처와 갱신

데이터 출처는 Steam의 공개 상점·리뷰·동시 접속자 정보와 에픽게임즈·GOG 공개 상점 목록입니다.
자동 수집은 하루 2회 예약되어 있습니다. 항목별 확인 시점은 다를 수 있으며,
수집 실패나 지연이 발생할 수 있습니다. 구매·수령 전 각 상점에서 현재 가격을 확인하세요.
"""


def build_robots() -> str:
    sm = f"\nSitemap: {abs_url('sitemap.xml')}" if config.SITE_URL else ""
    return f"User-agent: *\nAllow: /\n{sm}\n"



def build_compare(games: list[dict], updated: str, freshness: dict, recent_drops_map: dict) -> str:
    html = '''
<div class="dhero" style="text-align:center; padding: 2rem 1rem;">
  <h1>게임 비교</h1>
  <p class="sub">비교함 데이터는 이 브라우저에만 임시로 저장됩니다. · <a href="recently-viewed.html" style="color:var(--brand); text-decoration:underline; font-size:13px;">최근 본 게임 보기 →</a></p>
</div>

<div id="compareApp"></div>

<script>
(function(){
  function el(tag, text, cls) {
    var e = document.createElement(tag);
    if(text) e.textContent = text;
    if(cls) e.className = cls;
    return e;
  }

  function render() {
    var app = document.getElementById('compareApp');
    app.innerHTML = '';
    var arr = window.steamCompare ? window.steamCompare.read() : [];

    if (arr.length === 0) {
      var empty = el('div', '', 'empty-state');
      empty.textContent = '비교함이 비었습니다.';
      var br = document.createElement('br');
      var br2 = document.createElement('br');
      var a = el('a', '홈으로 돌아가기', 'btn btn-p');
      a.href = 'index.html';
      empty.appendChild(br);
      empty.appendChild(br2);
      empty.appendChild(a);
      app.appendChild(empty);
      return;
    }

    var container = el('div', '', 'compare-container');
    if (arr.length === 3) {
      container.classList.add('compare-three');
      container.appendChild(el('p', '표를 좌우로 스크롤해 세 게임을 비교하세요.', 'scroll-hint'));
    }
    var table = el('table', '', 'compare-table');
    var tbody = document.createElement('tbody');

    var rows = [
      { key: '게임', render: function(g, td) {
          var a = el('a');
          a.href = 'game/' + g.appid + '.html';
          if (g.header_image && (g.header_image.indexOf('http://') === 0 || g.header_image.indexOf('https://') === 0)) {
            var img = el('img');
            img.src = g.header_image;
            img.alt = g.name + ' 표지';
            a.appendChild(img);
          }
          var b = el('b', g.name);
          a.appendChild(b);
          td.appendChild(a);
      } },
      { key: '저장 당시 가격', render: function(g, td) {
          if (g.is_free) { td.textContent = '무료'; return; }
          if (!g.price_final) { td.textContent = '정보 없음'; return; }
          var b = el('b', g.price_final.toLocaleString('ko-KR') + '원');
          td.appendChild(b);
          if (g.discount_pct) {
            td.appendChild(document.createElement('br'));
            var sp = el('span', '-' + g.discount_pct + '%');
            sp.style.color = 'var(--accent)';
            td.appendChild(sp);
          }
      } },
      { key: '관측 최저가', render: function(g, td) {
          td.textContent = g.lowest_seen ? g.lowest_seen.toLocaleString('ko-KR') + '원' : '정보 없음';
      } },
      { key: 'Steam 리뷰', render: function(g, td) {
          if (!g.review_label) {
            td.textContent = g.review_count > 0 ? '스팀 리뷰 ' + g.review_count.toLocaleString('ko-KR') + '개' : '정보 없음';
            return;
          }
          var text = g.review_label;
          if (g.review_positive_pct !== '' && g.review_positive_pct !== null && g.review_positive_pct !== undefined) text += ' (' + g.review_positive_pct + '%)';
          if (g.review_count > 0) text += ' · ' + g.review_count.toLocaleString('ko-KR') + '개';
          td.textContent = text;
      } },
      { key: '한국어', render: function(g, td) { td.textContent = g.korean ? '지원' : '미지원'; } },
      { key: '가격 확인일 (저장 당시)', render: function(g, td) {
          var note = (g.price_note || '').replace(/^가격 확인\\s+/, '');
          td.textContent = note || '확인일 미확인 · Steam에서 확인하세요';
      } },
      { key: '최근 인하', render: function(g, td) {
          if (g.recent_drop_amount) {
            var sp = el('span', '최근 ' + g.recent_drop_amount.toLocaleString('ko-KR') + '원 인하');
            sp.style.color = 'var(--accent)';
            td.appendChild(sp);
          } else {
            td.textContent = '해당 없음';
          }
      } },
      { key: '데모', render: function(g, td) { td.textContent = g.has_demo ? '있음' : '없음'; } },
      { key: 'Steam 동접', render: function(g, td) { td.textContent = '상세 페이지에서 최신값 확인'; } },
      { key: '출시', render: function(g, td) { td.textContent = g.release_text || '정보 없음'; } },
      { key: '관리', render: function(g, td) {
          var btn = el('button', '제거', 'btn btn-s del-btn');
          btn.dataset.remove = g.appid;
          btn.setAttribute('aria-label', g.name + ' 비교함에서 제거');
          td.appendChild(btn);
      } }
    ];

    rows.forEach(function(r) {
      var tr = document.createElement('tr');
      var th = el('th', r.key);
      th.setAttribute('scope', 'row');
      tr.appendChild(th);

      arr.forEach(function(g) {
        var td = document.createElement('td');
        if (g) r.render(g, td);
        tr.appendChild(td);
      });

      tbody.appendChild(tr);
    });

    table.appendChild(tbody);
    container.appendChild(table);
    app.appendChild(container);

    var divClear = el('div');
    divClear.style.textAlign = 'center';
    divClear.style.padding = '2rem';
    var clearBtn = el('button', '비교함 비우기', 'btn clear-btn');
    divClear.appendChild(clearBtn);
    app.appendChild(divClear);

    app.querySelectorAll('.del-btn').forEach(function(btn) {
      btn.addEventListener('click', function() {
        var id = Number(this.dataset.remove);
        var cur = window.steamCompare.read();
        var idx = -1;
        for (var i=0; i<cur.length; i++) if(cur[i].appid === id) idx = i;
        if (idx > -1) cur.splice(idx, 1);
        window.steamCompare.write(cur);
        if (window.steamCompare.paint) window.steamCompare.paint();
        render();
      });
    });

    if (clearBtn) {
      clearBtn.addEventListener('click', function() {
        window.steamCompare.write([]);
        if (window.steamCompare.paint) window.steamCompare.paint();
        render();
      });
    }
  }

  document.addEventListener('DOMContentLoaded', render);
})();
</script>
'''
    return page("게임 비교 - GameDil", html, updated, depth=0, freshness=freshness, desc="최대 3개의 게임을 한눈에 비교합니다.", extra_head='<meta name="robots" content="noindex,follow">')


# 상세 페이지 2만여 개가 같은 인라인 스크립트(약 27KB)를 반복하면 사이트가 GitHub Pages
# 한도(1GB)를 넘는다. 여러 페이지에 반복되는 스크립트는 공용 파일로 빼서 한 번만 받게 한다.
# 같은 자리에서 동기 실행되므로 동작 순서는 인라인과 같다.
SHARED_SCRIPT_MIN_PAGES = 50
SHARED_SCRIPT_MIN_CHARS = 400
_INLINE_SCRIPT_RE = re.compile(r"<script>(.*?)</script>", re.S)


class SharedScripts:
    def __init__(self, site_dir: str):
        self.site_dir = site_dir
        self.seen: dict[str, int] = {}
        self.files: dict[str, str] = {}

    def apply(self, text: str, prefix: str = "../") -> str:
        def repl(m):
            body = m.group(1)
            if len(body) < SHARED_SCRIPT_MIN_CHARS or "var pts" in body:
                return m.group(0)
            key = hashlib.sha1(body.encode("utf-8")).hexdigest()[:12]
            self.seen[key] = self.seen.get(key, 0) + 1
            if self.seen[key] < SHARED_SCRIPT_MIN_PAGES:
                return m.group(0)
            rel = self.files.get(key)
            if rel is None:
                rel = f"assets/js/{key}.js"
                os.makedirs(os.path.join(self.site_dir, "assets", "js"), exist_ok=True)
                with open(os.path.join(self.site_dir, rel), "w", encoding="utf-8") as f:
                    f.write(body)
                self.files[key] = rel
            return f'<script src="{prefix}{rel}"></script>'
        return _INLINE_SCRIPT_RE.sub(repl, text)


GAME_BUCKET_COUNT = 128
GAME_LOOKUP_JS = """<script>
async function loadGameRows(ids) {
  const buckets = new Set(Array.from(ids, Number).filter(Number.isSafeInteger)
    .filter(id => id > 0).map(id => Math.floor(id / 10) % BUCKET_COUNT));
  const rows = await Promise.all(Array.from(buckets, async bucket => {
    const response = await fetch('assets/game-buckets/' + bucket + '.json');
    if (!response.ok) throw new Error('게임 목록을 불러오지 못했습니다.');
    return response.json();
  }));
  return rows.flat();
}
</script>""".replace("BUCKET_COUNT", str(GAME_BUCKET_COUNT))


def build_my_games(updated: str, freshness: dict) -> str:
    html = GAME_LOOKUP_JS + '''
<div class="dhero" style="text-align:center; padding: 2rem 1rem 1rem;">
  <h1>내 찜 목록</h1>
  <p class="sub">브라우저에 저장된 찜 게임과 목표 가격을 확인합니다. · <a href="recently-viewed.html" style="color:var(--brand); text-decoration:underline; font-size:13px;">최근 본 게임 보기 →</a></p>
</div>

<div class="sec-wrap" style="max-width: 1040px; margin: 0 auto; padding: 0 1rem 3rem;">
  <div class="tools" id="myTools" style="display:none; justify-content: space-between; margin-bottom: 14px;">
    <div style="display:flex; align-items:center; gap:8px;">
      <span class="cnt" id="myCnt" style="font-weight:700; color:var(--ink-2);">0개</span>
      <select id="mySort" aria-label="정렬 기준">
        <option value="default">목표가 도달순</option>
        <option value="off">할인 큰 순</option>
        <option value="cheap">낮은 가격순</option>
        <option value="name">이름순</option>
      </select>
      <button id="shareBtn" class="btn btn-s" style="font-size:12px; padding: 4px 8px;" hidden>친구에게 공유</button>
    </div>
    <label class="sw"><input type="checkbox" id="myAdult"> 성인 게임 포함</label>
  </div>

  <div id="myApp"></div>
</div>

<script>
(function(){
  var WISH_KEY = 'steamdeal-wishlist-v1';
  var TARGET_KEY = 'steamdeal-target-price-v1';

  function readWish() {
    try {
      return new Set(JSON.parse(localStorage.getItem(WISH_KEY) || '[]').map(String));
    } catch(e) {
      return new Set();
    }
  }

  function writeWish(set) {
    try {
      localStorage.setItem(WISH_KEY, JSON.stringify(Array.from(set)));
    } catch(e) {}
  }

  function readTargets() {
    try {
      var raw = JSON.parse(localStorage.getItem(TARGET_KEY) || '{}');
      return raw && typeof raw === 'object' ? raw : {};
    } catch(e) {
      return {};
    }
  }

  function writeTargets(targets) {
    try {
      localStorage.setItem(TARGET_KEY, JSON.stringify(targets));
    } catch(e) {}
  }

  function el(tag, text, cls) {
    var e = document.createElement(tag);
    if (text) e.textContent = text;
    if (cls) e.className = cls;
    return e;
  }

  var allGames = null;
  var isLoading = false;
  var isError = false;

  var app = document.getElementById('myApp');
  var tools = document.getElementById('myTools');
  var sortSelect = document.getElementById('mySort');
  var adultCheck = document.getElementById('myAdult');
  var cntSpan = document.getElementById('myCnt');
  var shareBtn = document.getElementById('shareBtn');
  var visibleIds = [];

  function renderStatus() {
    app.innerHTML = '';
    if (isLoading) {
      var loading = el('div', '불러오는 중...', 'empty-state');
      app.appendChild(loading);
      return;
    }
    if (isError) {
      var err = el('div', '데이터를 불러오지 못했습니다. 잠시 후 다시 시도해 주세요.', 'empty-state');
      app.appendChild(err);
      return;
    }
  }

  function render() {
    if (isLoading || isError) {
      renderStatus();
      return;
    }

    var saved = readWish();
    var wishCount = saved.size;
    document.querySelectorAll('.wish-count').forEach(function(el){ el.textContent = wishCount; });
    visibleIds = [];
    shareBtn.hidden = true;

    if (wishCount === 0) {
      if (tools) tools.style.display = 'none';
      app.innerHTML = '';
      var empty = el('div', '', 'empty-state');
      var p = el('p', '아직 찜한 게임이 없습니다.');
      var br = document.createElement('br');
      var a = el('a', '홈으로 돌아가기', 'btn btn-p');
      a.href = 'index.html';
      empty.appendChild(p);
      empty.appendChild(br);
      empty.appendChild(a);
      app.appendChild(empty);
      return;
    }

    if (!allGames) {
      isLoading = true;
      renderStatus();
      loadGameRows(saved)
        .then(function(data) {
          isLoading = false;
          allGames = Array.isArray(data) ? data : [];
          render();
        })
        .catch(function() {
          isLoading = false;
          isError = true;
          renderStatus();
        });
      return;
    }

    var targets = readTargets();
    var myGames = allGames.filter(function(g) {
      return saved.has(String(g.appid));
    });

    var showAdult = adultCheck && adultCheck.checked;
    if (!showAdult) {
      myGames = myGames.filter(function(g) {
        return !g.adult;
      });
    }

    if (tools) tools.style.display = 'flex';
    if (cntSpan) cntSpan.textContent = myGames.length + '개';

    var sortMode = sortSelect ? sortSelect.value : 'default';
    function isHit(g) {
      var t = +targets[String(g.appid)] || 0;
      var p = +g.price || 0;
      return window.steamWishlist.freshPrice(g.price_date) && t > 0 && p > 0 && p <= t;
    }

    myGames.sort(function(a, b) {
      if (sortMode === 'default') {
        var hitA = isHit(a) ? 1 : 0;
        var hitB = isHit(b) ? 1 : 0;
        if (hitA !== hitB) return hitB - hitA;
        var offA = a.off || 0;
        var offB = b.off || 0;
        if (offA !== offB) return offB - offA;
        return (a.name || '').localeCompare(b.name || '');
      } else if (sortMode === 'off') {
        var offA = a.off || 0;
        var offB = b.off || 0;
        if (offA !== offB) return offB - offA;
        return (+a.price || 0) - (+b.price || 0);
      } else if (sortMode === 'cheap') {
        if ((+a.price || 0) !== (+b.price || 0)) return (+a.price || 0) - (+b.price || 0);
        return (a.name || '').localeCompare(b.name || '');
      } else if (sortMode === 'name') {
        return (a.name || '').localeCompare(b.name || '');
      }
      return 0;
    });

    visibleIds = myGames.map(function(g) { return g.appid; });
    shareBtn.hidden = !visibleIds.length;
    shareBtn.textContent = '현재 보이는 ' + Math.min(visibleIds.length, 30) + '개 공유';
    app.innerHTML = '';
    if (myGames.length === 0) {
      var noMsg = el('div', '', 'empty-state');
      noMsg.appendChild(el('p', '조건에 맞는 찜 게임이 없습니다.'));
      app.appendChild(noMsg);
      return;
    }

    var grid = el('div', '', 'grid');

    myGames.forEach(function(g) {
      var appidStr = String(g.appid);
      var currentTarget = +targets[appidStr] || 0;
      var currentPrice = +g.price || 0;
      var targetHit = isHit(g);

      var card = el('div', '', 'my-card');
      if (targetHit) card.classList.add('target-hit');

      var head = el('div', '', 'my-card-head');
      var imgLink = el('a');
      imgLink.href = 'game/' + g.appid + '.html';

      if (g.img && (g.img.indexOf('http://') === 0 || g.img.indexOf('https://') === 0)) {
        var img = document.createElement('img');
        img.src = g.img;
        img.alt = g.name + ' 표지';
        img.loading = 'lazy';
        img.decoding = 'async';
        imgLink.appendChild(img);
      } else {
        var ph = el('div', (g.name || '?').trim().substring(0, 2).toUpperCase(), 'ph');
        imgLink.appendChild(ph);
      }
      head.appendChild(imgLink);

      if (g.off && g.pf) {
        var rib = el('span', '-' + g.off + '%', 'ribbon ' + (g.off >= 75 ? 'r-hi' : 'r-lo'));
        head.appendChild(rib);
      }

      if (targetHit) {
        var hitBadge = el('span', '🎉 목표가 도달', 'my-hit-badge');
        head.appendChild(hitBadge);
      }
      card.appendChild(head);

      var body = el('div', '', 'my-card-body');
      var title = el('a', g.name, 'my-card-title');
      title.href = 'game/' + g.appid + '.html';
      body.appendChild(title);

      var chipsDiv = el('div', '', 'chips');
      if (g.atl && g.atl_txt) chipsDiv.appendChild(el('span', g.atl_txt, 't atl'));
      if (g.demo) chipsDiv.appendChild(el('span', '데모', 't demo'));
      if (g.soon) chipsDiv.appendChild(el('span', '출시예정', 't soon'));
      else if (g.new) chipsDiv.appendChild(el('span', '신작', 't new'));
      if (g.kr_ov) chipsDiv.appendChild(el('span', '압도적 한국어', 't kr-ov'));
      else if (g.kr) chipsDiv.appendChild(el('span', '한국어', 't kr'));
      while (chipsDiv.childNodes.length > 3) chipsDiv.removeChild(chipsDiv.lastChild);
      if (chipsDiv.childNodes.length > 0) body.appendChild(chipsDiv);

      var rc = '';
      if (g.r_lbl) {
        rc = '리뷰 ' + g.r_tot.toLocaleString('ko-KR');
        if (g.r_pct !== null && g.r_pct !== undefined) rc += ' · 긍정 ' + g.r_pct + '%';
      } else if (g.r_tot >= 10) {
        rc = '리뷰 ' + g.r_tot.toLocaleString('ko-KR');
      }
      if (g.gen) rc = g.gen + (rc ? ' · ' + rc : '');
      if (rc) {
        body.appendChild(el('div', rc, 'tagline'));
      }

      var priceRow = el('div', '', 'my-price-row');
      var priceBox = el('div', '', 'price');
      if (g.free) {
        priceBox.appendChild(el('span', '무료', 'now'));
      } else if (!currentPrice) {
        priceBox.appendChild(el('span', g.soon ? '출시 전' : '가격 미정', 'now'));
      } else {
        priceBox.appendChild(el('span', (g.pf ? '' : '마지막 확인가 ') + currentPrice.toLocaleString('ko-KR') + '원', 'now'));
        if (g.p_init && g.p_init > currentPrice) {
          priceBox.appendChild(el('span', g.p_init.toLocaleString('ko-KR') + '원', 'init'));
        }
      }
      priceRow.appendChild(priceBox);
      body.appendChild(priceRow);
      if (!g.pf) body.appendChild(el('div', g.price_note || '가격 확인일 미확인 · Steam에서 확인하세요', 'price-note tagline'));

      var targetPanel = el('div', '', 'my-target-panel');
      var targetView = el('div', '', 'my-target-view');
      var targetStatus = el('div', '', 'my-target-status' + (targetHit ? ' hit' : ''));

      if (currentTarget > 0) {
        var tText = el('span', '목표가: ' + currentTarget.toLocaleString('ko-KR') + '원', 'current-target');
        targetStatus.appendChild(tText);
        if (targetHit) {
          targetStatus.appendChild(el('span', '🎉 목표가 도달', 'target-hit-text'));
        }
        if (currentPrice > 0 && !window.steamWishlist.freshPrice(g.price_date)) {
          targetStatus.appendChild(el('span', '현재 가격 재확인 필요'));
        }
        targetView.appendChild(targetStatus);

        var actions = el('div', '', 'my-target-actions');
        var editBtn = el('button', '수정', 'btn btn-s');
        editBtn.type = 'button';
        var delBtn = el('button', '목표가 삭제', 'btn btn-s');
        delBtn.type = 'button';
        actions.appendChild(editBtn);
        actions.appendChild(delBtn);
        targetView.appendChild(actions);
      } else {
        targetStatus.appendChild(el('span', '목표 가격 미설정', 'current-target'));
        targetView.appendChild(targetStatus);

        var actions = el('div', '', 'my-target-actions');
        var setBtn = el('button', '+ 목표가 설정', 'btn btn-s');
        setBtn.type = 'button';
        actions.appendChild(setBtn);
        targetView.appendChild(actions);
      }
      targetPanel.appendChild(targetView);

      var targetEdit = el('div', '', 'my-target-edit');
      targetEdit.style.display = 'none';
      var editRow = el('div', '', 'target-row');
      var input = el('input', '', 'target-input');
      input.type = 'text';
      input.placeholder = '목표 가격 입력';
      if (currentTarget > 0) input.value = currentTarget.toLocaleString('ko-KR');

      input.addEventListener('input', function() {
        var val = this.value.replace(/[^0-9]/g, '');
        this.value = val ? Number(val).toLocaleString('ko-KR') : '';
      });

      var wonSpan = el('span', '원');
      var saveBtn = el('button', '저장', 'btn btn-s btn-p target-save');
      saveBtn.type = 'button';
      var cancelBtn = el('button', '취소', 'btn btn-s target-del');
      cancelBtn.type = 'button';

      editRow.appendChild(input);
      editRow.appendChild(wonSpan);
      editRow.appendChild(saveBtn);
      editRow.appendChild(cancelBtn);
      targetEdit.appendChild(editRow);
      targetPanel.appendChild(targetEdit);

      var showEdit = function() {
        targetView.style.display = 'none';
        targetEdit.style.display = 'block';
        input.focus();
      };
      var hideEdit = function() {
        targetEdit.style.display = 'none';
        targetView.style.display = 'block';
      };

      if (targetView.querySelector('button')) {
        targetView.querySelectorAll('button').forEach(function(b) {
          if (b.textContent === '수정' || b.textContent === '+ 목표가 설정') {
            b.addEventListener('click', showEdit);
          } else if (b.textContent === '목표가 삭제') {
            b.addEventListener('click', function() {
              var curT = readTargets();
              delete curT[appidStr];
              writeTargets(curT);
              if (window.steamWishlist && window.steamWishlist.paint) window.steamWishlist.paint();
              render();
            });
          }
        });
      }

      saveBtn.addEventListener('click', function() {
        var n = Number(input.value.replace(/[^0-9]/g, ''));
        var curT = readTargets();
        if (n > 0) {
          curT[appidStr] = n;
        } else {
          delete curT[appidStr];
        }
        writeTargets(curT);
        if (window.steamWishlist && window.steamWishlist.paint) window.steamWishlist.paint();
        render();
      });

      cancelBtn.addEventListener('click', hideEdit);

      body.appendChild(targetPanel);
      card.appendChild(body);

      var foot = el('div', '', 'my-card-foot');
      var detailBtn = el('a', '상세보기', 'btn btn-s');
      detailBtn.href = 'game/' + g.appid + '.html';

      var removeBtn = el('button', '찜 삭제', 'btn btn-s');
      removeBtn.type = 'button';
      removeBtn.setAttribute('aria-label', g.name + ' 찜 목록에서 삭제');
      removeBtn.addEventListener('click', function() {
        var curWish = readWish();
        curWish.delete(appidStr);
        writeWish(curWish);
        document.querySelectorAll('.wish-count').forEach(function(el){ el.textContent = curWish.size; });
        if (window.steamWishlist && window.steamWishlist.paint) window.steamWishlist.paint();
        render();
      });

      foot.appendChild(detailBtn);
      foot.appendChild(removeBtn);
      card.appendChild(foot);

      grid.appendChild(card);
    });

    app.appendChild(grid);
  }

  if (sortSelect) sortSelect.addEventListener('change', render);
  if (adultCheck) adultCheck.addEventListener('change', render);

  if (shareBtn) {
    shareBtn.addEventListener('click', function() {
      var arr = visibleIds;
      if (arr.length === 0) return;
      var trimmed = false;
      if (arr.length > 30) { arr = arr.slice(0, 30); trimmed = true; }
      var url = location.origin + '/shared-games.html#ids=' + arr.join(',');
      var msg = trimmed ? '공유 링크는 최대 30개까지만 포함됩니다.' : '링크가 복사되었습니다. 친구에게 공유해보세요!';

      if (navigator.clipboard && window.isSecureContext) {
        navigator.clipboard.writeText(url).then(function() {
          alert(msg);
        }).catch(function() {
          prompt('아래 링크를 복사하세요:', url);
        });
      } else {
        prompt('아래 링크를 복사하세요:', url);
      }
    });
  }

  document.addEventListener('DOMContentLoaded', render);
})();
</script>
'''
    return page("내 찜 목록 — GameDil", html, updated, depth=0, freshness=freshness, desc="브라우저에 저장된 찜 게임과 목표 가격을 확인합니다.", extra_head='<meta name="robots" content="noindex,follow">')


def build_shared_games(updated: str, freshness: dict) -> str:
    html = GAME_LOOKUP_JS + '''
<div class="dhero" style="text-align:center; padding: 2rem 1rem 1rem;">
  <h1>공유받은 찜 목록</h1>
  <p class="sub">친구가 공유한 게임 목록입니다.</p>
</div>

<div class="sec-wrap" style="max-width: 1040px; margin: 0 auto; padding: 0 1rem 3rem;">
  <div class="tools" id="myTools" style="display:none; justify-content: space-between; margin-bottom: 14px;">
    <div style="display:flex; align-items:center; gap:8px;">
      <span class="cnt" id="myCnt" style="font-weight:700; color:var(--ink-2);">0개</span>
      <select id="mySort" aria-label="정렬 기준">
        <option value="shared">공유한 순서</option>
        <option value="off">할인 큰 순</option>
        <option value="cheap">낮은 가격순</option>
        <option value="name">이름순</option>
      </select>
    </div>
    <div style="display:flex; align-items:center; gap:8px;">
      <button id="addAllBtn" class="btn btn-p btn-s" style="font-size:12px; padding: 4px 8px;">내 찜 목록에 추가</button>
      <label class="sw"><input type="checkbox" id="myAdult"> 성인 게임 포함</label>
    </div>
  </div>

  <div id="myApp"></div>
</div>

<script>
(function(){
  function readHashWish() {
    var h = location.hash;
    if (h.indexOf('#ids=') !== 0) return new Set();
    var arr = h.slice(5).split(',').filter(function(x) { return /^[0-9]+$/.test(x); });
    return new Set(arr);
  }

  function el(tag, text, cls) {
    var e = document.createElement(tag);
    if (text) e.textContent = text;
    if (cls) e.className = cls;
    return e;
  }

  var allGames = null;
  var loadedHash = null;
  var isLoading = false;
  var isError = false;
  var currentDisplayed = [];

  var app = document.getElementById('myApp');
  var tools = document.getElementById('myTools');
  var sortSelect = document.getElementById('mySort');
  var addAllBtn = document.getElementById('addAllBtn');
  var cntSpan = document.getElementById('myCnt');
  var adultCheck = document.getElementById('myAdult');

  function renderStatus() {
    currentDisplayed = [];
    tools.style.display = 'none';
    app.innerHTML = '';
    if (isLoading) {
      app.appendChild(el('div', '불러오는 중...', 'empty-state'));
      return;
    }
    if (isError) {
      app.appendChild(el('div', '데이터를 불러오지 못했습니다. 잠시 후 다시 시도해 주세요.', 'empty-state'));
      return;
    }
  }

  function render() {
    if (isLoading || isError) {
      renderStatus();
      return;
    }

    var saved = readHashWish();
    var wishCount = saved.size;

    if (wishCount === 0) {
      if (tools) tools.style.display = 'none';
      app.innerHTML = '';
      var empty = el('div', '', 'empty-state');
      var p = el('p', '공유된 게임 목록이 없거나 잘못된 링크입니다.');
      var br = document.createElement('br');
      var a = el('a', '홈으로 돌아가기', 'btn btn-p');
      a.href = 'index.html';
      empty.appendChild(p);
      empty.appendChild(br);
      empty.appendChild(a);
      app.appendChild(empty);
      return;
    }

    if (!allGames || loadedHash !== location.hash) {
      loadedHash = location.hash;
      isLoading = true;
      renderStatus();
      loadGameRows(saved)
        .then(function(data) {
          isLoading = false;
          allGames = Array.isArray(data) ? data : [];
          render();
        })
        .catch(function() {
          isLoading = false;
          isError = loadedHash === location.hash;
          render();
        });
      return;
    }

    var myGames = allGames.filter(function(g) {
      return saved.has(String(g.appid));
    });

    var showAdult = adultCheck && adultCheck.checked;
    if (!showAdult) {
      myGames = myGames.filter(function(g) {
        return !g.adult;
      });
    }

    currentDisplayed = myGames;
    if (myGames.length === 0) {
      tools.style.display = allGames.some(g => saved.has(String(g.appid)) && g.adult) ? 'flex' : 'none';
      cntSpan.textContent = '0개';
      addAllBtn.disabled = true;
      app.innerHTML = '';
      var empty = el('div', '', 'empty-state');
      var p = el('p', '조건에 맞는 게임이 없습니다.');
      var br = document.createElement('br');
      var a = el('a', '홈으로 돌아가기', 'btn btn-p');
      a.href = 'index.html';
      empty.appendChild(p);
      empty.appendChild(br);
      empty.appendChild(a);
      app.appendChild(empty);
      return;
    }

    if (tools) tools.style.display = 'flex';
    if (cntSpan) cntSpan.textContent = myGames.length + '개';

    addAllBtn.disabled = false;
    if (sortSelect) {
      var sv = sortSelect.value;
      var order = new Map(Array.from(saved, (id, i) => [id, i]));
      myGames.sort(function(a, b) {
        if (sv === 'shared') return order.get(String(a.appid)) - order.get(String(b.appid));
        if (sv === 'off') {
          var oa = a.off || 0; var ob = b.off || 0;
          if (oa !== ob) return ob - oa;
        } else if (sv === 'cheap') {
          var fa = (a.price === 0 && a.free === 1);
          var fb = (b.price === 0 && b.free === 1);
          var pa = (a.price !== undefined && a.price > 0) ? a.price : (fa ? 0 : Infinity);
          var pb = (b.price !== undefined && b.price > 0) ? b.price : (fb ? 0 : Infinity);
          if (pa !== pb) return pa - pb;
        }
        return (a.name || '').localeCompare(b.name || '', 'ko');
      });
    }

    app.innerHTML = '';
    var grid = el('div', '', 'grid');

    myGames.forEach(function(g) {
      var currentPrice = g.price || 0;
      var card = el('div', '', 'my-card');

      var head = el('div', '', 'my-card-head');
      var imgLink = el('a');
      imgLink.href = 'game/' + g.appid + '.html';

      if (g.img && (g.img.indexOf('http://') === 0 || g.img.indexOf('https://') === 0)) {
        var img = document.createElement('img');
        img.src = g.img;
        img.alt = g.name + ' 표지';
        img.loading = 'lazy';
        img.decoding = 'async';
        imgLink.appendChild(img);
      } else {
        var ph = el('div', (g.name || '?').trim().substring(0, 2).toUpperCase(), 'ph');
        imgLink.appendChild(ph);
      }
      head.appendChild(imgLink);

      if (g.off && g.pf) {
        var rib = el('span', '-' + g.off + '%', 'ribbon ' + (g.off >= 75 ? 'r-hi' : 'r-lo'));
        head.appendChild(rib);
      }
      card.appendChild(head);

      var body = el('div', '', 'my-card-body');
      var title = el('a', g.name, 'my-card-title');
      title.href = 'game/' + g.appid + '.html';
      body.appendChild(title);

      var chipsDiv = el('div', '', 'chips');
      if (g.atl && g.atl_txt) chipsDiv.appendChild(el('span', g.atl_txt, 't atl'));
      if (g.demo) chipsDiv.appendChild(el('span', '데모', 't demo'));
      if (g.soon) chipsDiv.appendChild(el('span', '출시예정', 't soon'));
      else if (g.new) chipsDiv.appendChild(el('span', '신작', 't new'));
      if (g.kr_ov) chipsDiv.appendChild(el('span', '압도적 한국어', 't kr-ov'));
      else if (g.kr) chipsDiv.appendChild(el('span', '한국어', 't kr'));
      while (chipsDiv.childNodes.length > 3) chipsDiv.removeChild(chipsDiv.lastChild);
      if (chipsDiv.childNodes.length > 0) body.appendChild(chipsDiv);

      var rc = '';
      if (g.r_lbl) {
        rc = '리뷰 ' + g.r_tot.toLocaleString('ko-KR');
        if (g.r_pct !== null && g.r_pct !== undefined) rc += ' · 긍정 ' + g.r_pct + '%';
      } else if (g.r_tot >= 10) {
        rc = '리뷰 ' + g.r_tot.toLocaleString('ko-KR');
      }
      if (g.gen) rc = g.gen + (rc ? ' · ' + rc : '');
      if (rc) {
        body.appendChild(el('div', rc, 'tagline'));
      }

      var priceRow = el('div', '', 'my-price-row');
      var priceBox = el('div', '', 'price');
      if (g.free) {
        priceBox.appendChild(el('span', '무료', 'now'));
      } else if (!currentPrice) {
        priceBox.appendChild(el('span', g.soon ? '출시 전' : '가격 미정', 'now'));
      } else {
        priceBox.appendChild(el('span', (g.pf ? '' : '마지막 확인가 ') + currentPrice.toLocaleString('ko-KR') + '원', 'now'));
        if (g.p_init && g.p_init > currentPrice) {
          priceBox.appendChild(el('span', g.p_init.toLocaleString('ko-KR') + '원', 'init'));
        }
      }
      priceRow.appendChild(priceBox);
      body.appendChild(priceRow);
      if (!g.pf) body.appendChild(el('div', g.price_note || '가격 확인일 미확인 · Steam에서 확인하세요', 'price-note tagline'));

      card.appendChild(body);

      var foot = el('div', '', 'my-card-foot');
      var detailBtn = el('a', '상세보기', 'btn btn-s');
      detailBtn.href = 'game/' + g.appid + '.html';

      foot.appendChild(detailBtn);
      card.appendChild(foot);
      grid.appendChild(card);
    });

    app.appendChild(grid);
  }

  if (sortSelect) sortSelect.addEventListener('change', render);
  if (adultCheck) adultCheck.addEventListener('change', render);

  if (addAllBtn) {
    addAllBtn.addEventListener('click', function() {
      if (currentDisplayed.length === 0) return;
      var arr = currentDisplayed.map(function(g) { return String(g.appid); });
      var WISH_KEY = 'steamdeal-wishlist-v1';
      var current;
      try {
        current = new Set(JSON.parse(localStorage.getItem(WISH_KEY) || '[]').map(String));
      } catch(e) {
        current = new Set();
      }
      arr.forEach(function(id) { current.add(String(id)); });
      try {
        localStorage.setItem(WISH_KEY, JSON.stringify(Array.from(current)));
      } catch(e) {}
      alert('공유받은 찜 목록이 내 찜 목록에 추가되었습니다.');
      window.location.href = 'my-games.html';
    });
  }

  window.addEventListener('hashchange', function() { isError = false; render(); });
  document.addEventListener('DOMContentLoaded', render);
})();
</script>
'''
    return page("공유받은 찜 목록 — GameDil", html, updated, depth=0, freshness=freshness, desc="친구가 공유한 게임 목록입니다.", extra_head='<meta name="robots" content="noindex,follow">')


def build_recently_viewed(updated: str, freshness: dict) -> str:
    html = GAME_LOOKUP_JS + '''
<div class="dhero" style="text-align:center; padding: 2rem 1rem 1rem;">
  <h1>최근 본 게임</h1>
  <p class="sub">이 기기에서 최근 확인한 게임 목록입니다. (최대 12개 저장)
    <br><a href="my-games.html" style="color:var(--brand); text-decoration:underline; font-size:13px;">내 찜 목록 가기 →</a>
  </p>
</div>

<div class="sec-wrap" style="max-width: 1040px; margin: 0 auto; padding: 0 1rem 3rem;">
  <div class="tools" id="recentTools" style="display:none; justify-content: space-between; margin-bottom: 14px;">
    <span class="cnt" id="recentCnt" style="font-weight:700; color:var(--ink-2);">0개</span>
    <button type="button" id="recentClear" class="btn btn-s">전체 비우기</button>
  </div>

  <div id="recentApp"></div>
</div>

<script>
(function(){
  var KEY = 'gamedil-recently-viewed-v1';

  function readRecent() {
    try {
      var raw = JSON.parse(localStorage.getItem(KEY) || '[]');
      if (!Array.isArray(raw)) return [];
      var res = [];
      for (var i = 0; i < raw.length; i++) {
        var n = parseInt(raw[i], 10);
        if (n > 0 && res.indexOf(n) === -1) {
          res.push(n);
          if (res.length >= 12) break;
        }
      }
      return res;
    } catch(e) {
      return [];
    }
  }

  function writeRecent(arr) {
    try {
      localStorage.setItem(KEY, JSON.stringify(arr));
    } catch(e) {}
  }

  function el(tag, text, cls) {
    var e = document.createElement(tag);
    if (text) e.textContent = text;
    if (cls) e.className = cls;
    return e;
  }

  var allGames = null;
  var isLoading = false;
  var isError = false;

  var app = document.getElementById('recentApp');
  var tools = document.getElementById('recentTools');
  var cntSpan = document.getElementById('recentCnt');
  var clearBtn = document.getElementById('recentClear');

  function renderStatus() {
    app.innerHTML = '';
    if (isLoading) {
      app.appendChild(el('div', '불러오는 중...', 'empty-state'));
      return;
    }
    if (isError) {
      app.appendChild(el('div', '데이터를 불러오지 못했습니다. 잠시 후 다시 시도해 주세요.', 'empty-state'));
      return;
    }
  }

  function render() {
    if (isLoading || isError) {
      renderStatus();
      return;
    }

    var recentIds = readRecent();
    if (recentIds.length === 0) {
      if (tools) tools.style.display = 'none';
      app.innerHTML = '';
      var empty = el('div', '', 'empty-state');
      empty.appendChild(el('p', '최근 본 게임이 없습니다.'));
      empty.appendChild(document.createElement('br'));
      var a = el('a', '홈으로 돌아가기', 'btn btn-p');
      a.href = 'index.html';
      empty.appendChild(a);
      app.appendChild(empty);
      return;
    }

    if (!allGames) {
      isLoading = true;
      renderStatus();
      loadGameRows(recentIds)
        .then(function(data) {
          isLoading = false;
          allGames = Array.isArray(data) ? data : [];
          render();
        })
        .catch(function() {
          isLoading = false;
          isError = true;
          renderStatus();
        });
      return;
    }

    var gameMap = {};
    for (var i = 0; i < allGames.length; i++) {
      var g = allGames[i];
      gameMap[g.appid] = g;
    }

    var validGames = [];
    var cleanedIds = [];
    var dirty = false;

    for (var j = 0; j < recentIds.length; j++) {
      var id = recentIds[j];
      var gObj = gameMap[id];
      if (gObj) {
        if (gObj.adult) {
          dirty = true;
          continue;
        }
        validGames.push(gObj);
        cleanedIds.push(id);
      } else {
        cleanedIds.push(id);
      }
    }

    if (dirty) {
      writeRecent(cleanedIds);
    }

    if (validGames.length === 0) {
      if (tools) tools.style.display = 'none';
      app.innerHTML = '';
      var emptyNoValid = el('div', '', 'empty-state');
      emptyNoValid.appendChild(el('p', '최근 본 게임이 없습니다.'));
      emptyNoValid.appendChild(document.createElement('br'));
      var aBack = el('a', '홈으로 돌아가기', 'btn btn-p');
      aBack.href = 'index.html';
      emptyNoValid.appendChild(aBack);
      app.appendChild(emptyNoValid);
      return;
    }

    if (tools) tools.style.display = 'flex';
    if (cntSpan) cntSpan.textContent = validGames.length + '개';

    app.innerHTML = '';
    var grid = el('div', '', 'grid');

    validGames.forEach(function(g) {
      var card = el('div', '', 'my-card');

      var head = el('div', '', 'my-card-head');
      var imgLink = el('a');
      imgLink.href = 'game/' + g.appid + '.html';

      if (g.img && (g.img.indexOf('http://') === 0 || g.img.indexOf('https://') === 0)) {
        var img = document.createElement('img');
        img.src = g.img;
        img.alt = g.name + ' 표지';
        img.loading = 'lazy';
        img.decoding = 'async';
        imgLink.appendChild(img);
      } else {
        var ph = el('div', (g.name || '?').trim().substring(0, 2).toUpperCase(), 'ph');
        imgLink.appendChild(ph);
      }
      head.appendChild(imgLink);

      if (g.off && g.pf) {
        var rib = el('span', '-' + g.off + '%', 'ribbon ' + (g.off >= 75 ? 'r-hi' : 'r-lo'));
        head.appendChild(rib);
      }
      card.appendChild(head);

      var body = el('div', '', 'my-card-body');
      var title = el('a', g.name, 'my-card-title');
      title.href = 'game/' + g.appid + '.html';
      body.appendChild(title);

      var chipsDiv = el('div', '', 'chips');
      if (g.atl && g.atl_txt) chipsDiv.appendChild(el('span', g.atl_txt, 't atl'));
      if (g.demo) chipsDiv.appendChild(el('span', '데모', 't demo'));
      if (g.soon) chipsDiv.appendChild(el('span', '출시예정', 't soon'));
      else if (g.new) chipsDiv.appendChild(el('span', '신작', 't new'));
      if (g.kr_ov) chipsDiv.appendChild(el('span', '압도적 한국어', 't kr-ov'));
      else if (g.kr) chipsDiv.appendChild(el('span', '한국어', 't kr'));
      while (chipsDiv.childNodes.length > 3) chipsDiv.removeChild(chipsDiv.lastChild);
      if (chipsDiv.childNodes.length > 0) body.appendChild(chipsDiv);

      var rc = '';
      if (g.r_lbl) {
        rc = '리뷰 ' + g.r_tot.toLocaleString('ko-KR');
        if (g.r_pct !== null && g.r_pct !== undefined) rc += ' · 긍정 ' + g.r_pct + '%';
      } else if (g.r_tot >= 10) {
        rc = '리뷰 ' + g.r_tot.toLocaleString('ko-KR');
      }
      if (g.gen) rc = g.gen + (rc ? ' · ' + rc : '');
      if (rc) body.appendChild(el('div', rc, 'tagline'));

      var priceRow = el('div', '', 'my-price-row');
      var priceBox = el('div', '', 'price');
      var currentPrice = +g.price || 0;
      if (g.free) {
        priceBox.appendChild(el('span', '무료', 'now'));
      } else if (!currentPrice) {
        priceBox.appendChild(el('span', g.soon ? '출시 전' : '가격 미정', 'now'));
      } else {
        priceBox.appendChild(el('span', (g.pf ? '' : '마지막 확인가 ') + currentPrice.toLocaleString('ko-KR') + '원', 'now'));
        if (g.p_init && g.p_init > currentPrice) {
          priceBox.appendChild(el('span', g.p_init.toLocaleString('ko-KR') + '원', 'init'));
        }
      }
      priceRow.appendChild(priceBox);
      body.appendChild(priceRow);
      if (!g.pf) body.appendChild(el('div', g.price_note || '가격 확인일 미확인 · Steam에서 확인하세요', 'price-note tagline'));
      card.appendChild(body);

      var foot = el('div', '', 'my-card-foot');
      var detailBtn = el('a', '상세보기', 'btn btn-s');
      detailBtn.href = 'game/' + g.appid + '.html';

      var removeBtn = el('button', '삭제', 'btn btn-s');
      removeBtn.type = 'button';
      removeBtn.setAttribute('aria-label', g.name + ' 최근 본 목록에서 삭제');
      removeBtn.addEventListener('click', function() {
        var cur = readRecent();
        var nextArr = cur.filter(function(x) { return x !== g.appid; });
        writeRecent(nextArr);
        render();
      });

      foot.appendChild(detailBtn);
      foot.appendChild(removeBtn);
      card.appendChild(foot);

      grid.appendChild(card);
    });

    app.appendChild(grid);
  }

  if (clearBtn) {
    clearBtn.addEventListener('click', function() {
      writeRecent([]);
      render();
    });
  }

  document.addEventListener('DOMContentLoaded', render);
})();
</script>
'''
    return page("최근 본 게임 — GameDil", html, updated, depth=0, freshness=freshness, desc="브라우저에 기록된 최근 본 게임 목록을 확인합니다.", extra_head='<meta name="robots" content="noindex,follow">')


def build_pick(updated: str, freshness: dict, games: list[dict] | None = None) -> str:
    """기존 가챠 URL을 새 카테고리로 안내하는 호환 페이지."""
    return page(
        "인디게임 추천으로 이동 — GameDil",
        '<section><h1>인디게임 추천으로 이동합니다</h1>'
        '<p><a class="btn btn-p" href="indie-games.html">인디게임 추천 보기 →</a></p></section>',
        updated, canonical="indie-games.html", freshness=freshness,
        extra_head='<meta name="robots" content="noindex,follow">'
                   '<meta http-equiv="refresh" content="0;url=indie-games.html">',
    )


def build_status(games: list[dict], updated: str, freshness: dict,
                 recent_drops: list[dict] | None = None) -> str:
    """운영 상태 리포트: 수집/빌드 상태, 지표, 데이터 품질 경고."""
    total_games = len(games)
    public_games = sum(1 for g in games if not g.get("adult"))
    korean_games = sum(1 for g in games if g.get("korean"))
    demo_games = sum(1 for g in games if g.get("has_demo") or g.get("app_type") == "demo")
    soon_games = sum(1 for g in games if g.get("coming_soon"))
    history_games = sum(1 for g in games if (g.get("history") or g.get("days_tracked", 0) > 0))
    trailer_games = sum(1 for g in games if g.get("movie_mp4") or g.get("movie_webm"))
    recent_drops_count = len(recent_drops) if recent_drops is not None else sum(1 for g in games if g.get("last_drop_date"))
    unchecked_media_count = sum(1 for g in games if not g.get("media_checked_at"))
    no_history_count = total_games - history_games

    cls = freshness.get("class", "ok")
    if cls == "ok":
        status_text = "정상"
        dot_class = "st-ok"
    elif cls == "late":
        status_text = "갱신 지연"
        dot_class = "st-late"
    else:
        status_text = "갱신 멈춤"
        dot_class = "st-stale"

    updated_display = freshness.get("display") or updated or "수집 중"

    # 품질 경고 판정
    alerts = []
    if cls == "late":
        alerts.append({
            "type": "warn",
            "title": "업데이트 지연",
            "text": f"마지막 수집 이후 시간이 다소 경과했습니다 ({esc(updated_display)} 기준). GitHub Actions 스케줄 정상 작동 여부를 확인해주세요."
        })
    elif cls in ("stale", "needs"):
        alerts.append({
            "type": "error",
            "title": "갱신 멈춤",
            "text": f"데이터가 장시간 갱신되지 않았습니다 ({esc(updated_display)} 기준). GitHub Actions 실행 상태를 점검해주세요."
        })

    paid_released = [g for g in games if not g.get("coming_soon") and not g.get("is_free")
                     and g.get("app_type", "game") == "game"]
    paid_total = len(paid_released)
    paid_no_history = sum(1 for g in paid_released
                          if not (g.get("history") or g.get("days_tracked", 0) > 0))
    warn_no_price = getattr(config, "STATUS_WARN_NO_PRICE_RATIO", 0.30)
    no_history_ratio = (paid_no_history / paid_total) if paid_total > 0 else 0
    if paid_total > 0 and no_history_ratio > warn_no_price:
        pct = round(no_history_ratio * 100, 1)
        alerts.append({
            "type": "warn",
            "title": "가격 이력 미수집 비율 높음",
            "text": f"유료 출시 게임 {paid_total:,}개 중 {pct}%({paid_no_history:,}개)의 가격 이력이 아직 없습니다. 신규 추가된 게임의 가격 수집이 진행 중일 수 있습니다."
        })

    warn_unchecked = getattr(config, "STATUS_WARN_UNCHECKED_MEDIA_RATIO", 0.40)
    unchecked_ratio = (unchecked_media_count / total_games) if total_games > 0 else 0
    if total_games > 0 and unchecked_ratio > warn_unchecked:
        pct = round(unchecked_ratio * 100, 1)
        alerts.append({
            "type": "info",
            "title": "트레일러 미확인 게임 다수",
            "text": f"전체 {total_games:,}개 중 {pct}%({unchecked_media_count:,}개)의 미디어 확인이 아직 완료되지 않았습니다. 백필 진행 중일 수 있습니다."
        })

    if not alerts:
        alerts_html = '<div class="status-alert alert-ok"><strong>정상 운영:</strong> 모든 데이터 갱신 및 품질 지표가 기준 범위 내에서 정상 동작하고 있습니다.</div>'
    else:
        alerts_html = "".join(
            f'<div class="status-alert alert-{a["type"]}"><strong>{esc(a["title"])}:</strong> {a["text"]}</div>'
            for a in alerts
        )

    cards_data = [
        ("마지막 갱신 시각", updated_display, "Steam 가격 데이터 관측 기준"),
        ("갱신 상태", status_text, f"상태 코드: {esc(freshness.get('label', status_text))}"),
        ("추적 게임 수", f"{total_games:,}개" if total_games else "0개", "DB에 등록된 전체 게임"),
        ("성인 제외 공개 게임 수", f"{public_games:,}개" if total_games else "0개", "기본 공개 노출 게임"),
        ("한국어 지원 게임 수", f"{korean_games:,}개" if total_games else "0개", "한국어 인터페이스/자막/음성"),
        ("데모 가능 게임 수", f"{demo_games:,}개" if total_games else "0개", "체험판 플레이 가능"),
        ("출시 예정 게임 수", f"{soon_games:,}개" if total_games else "0개", "발매 예정 등록 게임"),
        ("가격 이력 보유 게임 수", f"{history_games:,}개" if total_games else "0개", "1회 이상 가격 관측 기록"),
        ("트레일러 확보 게임 수", f"{trailer_games:,}개" if total_games else "0개", "미디어 재생 URL 보유"),
        ("최근 가격 인하 게임 수", f"{recent_drops_count:,}개" if total_games else "0개", "최근 7일 내 가격 인하"),
    ]

    cards_html = "".join(
        f'<div class="status-card">'
        f'<span class="st-label">{esc(label)}</span>'
        f'<div class="st-val">{esc(val)}</div>'
        f'<span class="st-sub">{esc(sub)}</span>'
        f'</div>'
        for label, val, sub in cards_data
    )

    body = f"""<div class="status-wrap">
  <div class="status-header">
    <h1>GameDil 운영 상태</h1>
    <p>데이터 수집·빌드 파이프라인 및 서비스 품질 모니터링</p>
  </div>

  <div class="status-banner" role="status" aria-label="수집 파이프라인 운영 상태">
    <div class="status-banner-left">
      <div class="status-indicator">
        <span class="status-dot {dot_class}" aria-hidden="true"></span>
        <span>수집 상태: {status_text}</span>
      </div>
    </div>
    <div class="status-banner-right">
      <span>최근 관측 기준: <b>{esc(updated_display)}</b></span>
    </div>
  </div>

  <div class="status-alerts" role="region" aria-label="데이터 품질 경고">
    {alerts_html}
  </div>

  <div class="status-grid" role="region" aria-label="주요 운영 지표">
    {cards_html}
  </div>

  <div class="status-disclaimer">
    <p>ℹ️ 이 페이지는 운영 현황 참고용이며, 게임별 가격은 구매 전 Steam에서 확인하세요.</p>
  </div>
</div>"""

    return page("GameDil 운영 상태", body, updated, depth=0, freshness=freshness,
                desc="GameDil 데이터 수집 및 서비스 운영 현황",
                extra_head='<meta name="robots" content="noindex,follow">')


def build_404(updated: str, freshness: dict) -> str:
    """404 Not Found 페이지."""
    base = f"{config.SITE_URL}/" if config.SITE_URL else "/"
    body = f"""<div class="err-page">
  <div class="err-code" aria-hidden="true">404</div>
  <h1 class="err-title">찾는 페이지가 없어요</h1>
  <p class="err-desc">주소가 바뀌었거나 존재하지 않는 페이지입니다.</p>
  <div class="err-actions">
    <a class="btn btn-p" href="{base}index.html">홈으로 돌아가기</a>
    <a class="btn btn-s" href="{base}index.html#popular">지금 인기 게임 보기</a>
  </div>
</div>"""
    return page("페이지를 찾을 수 없어요 — GameDil", body, updated, depth=0,
                freshness=freshness, desc="주소가 바뀌었거나 존재하지 않는 페이지입니다.",
                extra_head='<meta name="robots" content="noindex,follow">', root_path=base)


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)-7s %(message)s")
    log = logging.getLogger("build")

    conn = store.connect()
    games = store.all_games(conn)
    # 소프트웨어는 목록·검색·사이트맵에서 빼고, 이미 알려진 상세 주소만 유지한다.
    software = [g for g in games if store.is_software(g)]
    games = [g for g in games if not store.is_software(g)]
    mark_unreleased_demos(games)
    top_sellers = store.load_top_sellers(conn)
    freebies = store.load_freebies(conn)
    last_collection = store.get_meta(conn, "last_collection_at")
    if not last_collection:
        # 메타 기록이 생기기 전 DB도 현재 동접/리뷰 수집 시각으로 최대한 정확히 표시한다.
        stamps = [g.get("players_checked_at") for g in games if g.get("players_checked_at")]
        stamps += [g.get("reviews_checked_at") for g in games if g.get("reviews_checked_at")]
        last_collection = max(stamps) if stamps else None
    conn.close()

    if not games:
        log.error("DB에 게임이 없다. 먼저 collect.py 를 실행할 것.")
        return 1

    freshness = freshness_info(last_collection)
    updated = freshness["display"] if last_collection else datetime.now(KST).strftime("%Y-%m-%d %H:%M")
    os.makedirs(os.path.join(config.SITE_DIR, "game"), exist_ok=True)

    recent_drops = get_recent_drops(games)
    recent_drops_map = {g['appid']: g for g in recent_drops}

    os.makedirs(os.path.join(config.SITE_DIR, "assets"), exist_ok=True)
    index_data = []
    release_today = store.release_today()
    for g in games:
        g_copy = dict(g)
        if g['appid'] in recent_drops_map:
            g_copy['recent_drop_amount'] = recent_drops_map[g['appid']]['recent_drop_amount']

        badge = atl_label(g_copy) if price_is_fresh(g_copy) else ""
        index_data.append({
            "appid": g_copy["appid"],
            "name": g_copy["name"],
            "n": g_copy["name"].lower(),
            "demo": 1 if (g_copy.get('has_demo') or g_copy.get('app_type')=='demo') else 0,
            "soon": 1 if g_copy.get('coming_soon') else 0,
            **({"release_overdue": 1} if g_copy.get('coming_soon')
               and not store.is_upcoming_release(g_copy, release_today) else {}),
            "new": 1 if store.is_new_release(g_copy) else 0,
            "kr": 1 if g_copy.get('korean') else 0,
            "adult": 1 if g_copy.get('adult') else 0,
            "off": g_copy.get('discount_pct') or 0,
            "price": g_copy.get('price_final') or 0,
            "price_note": price_note(g_copy),
            "price_date": g_copy.get("price_last") or "",
            "pf": 1 if price_is_fresh(g_copy) else 0,
            "p_init": g_copy.get('price_initial') or 0,
            "free": 1 if g_copy.get('is_free') else 0,
            "score": g_copy.get('score') or 0,
            "atl": int(bool(badge)),
            "atl_txt": badge.replace('<span class="t atl">', "").replace("</span>", ""),
            "img": g_copy.get("header_image") or "",
            "recent_drop": g_copy.get("recent_drop_amount") or 0,
            "players": (g_copy.get("players_current") or 0) if g_copy.get("players_at") else 0,
            "p_at": player_stamp(g_copy, "%H시") if g_copy.get("players_at") else "",
            "p_full": player_stamp(g_copy, "%m/%d %H:%M") if g_copy.get("players_at") else "",
            "p_delta": g_copy.get("player_delta") or 0,
            "r_lbl": review_label(g_copy) or "",
            "r_tot": g_copy.get("review_total") or g_copy.get("review_count") or 0,
            "r_pct": g_copy.get("review_positive_pct"), # can be None
            "dev": g_copy.get("developer") or g_copy.get("genres") or "",
            "gen": main_genre(g_copy),
            "kr_ov": 1 if g_copy.get("korean") and g_copy.get("developer") and is_overwhelming(g_copy) else 0,
            **({"al": "|".join(config.SEARCH_ALIASES[g_copy["appid"]])}
               if g_copy["appid"] in config.SEARCH_ALIASES else {}),
        })

    import json
    with open(os.path.join(config.SITE_DIR, "assets", "game-search-index.json"), "w", encoding="utf-8") as f:
        json.dump(index_data, f, ensure_ascii=False, separators=(',', ':'))

    def write(rel: str, text: str) -> None:
        with open(os.path.join(config.SITE_DIR, rel), "w", encoding="utf-8") as f:
            f.write(text)

    buckets = [[] for _ in range(GAME_BUCKET_COUNT)]
    for row in index_data:
        buckets[(row["appid"] // 10) % GAME_BUCKET_COUNT].append(row)
    os.makedirs(os.path.join(config.SITE_DIR, "assets/game-buckets"), exist_ok=True)
    for bucket, rows in enumerate(buckets):
        write(f"assets/game-buckets/{bucket}.json", json.dumps(rows, ensure_ascii=False, separators=(",", ":")))

    game_ids = {int(g["appid"]) for g in games}
    write("assets/game-autocomplete.json", autocomplete_index_json(index_data))
    write("style.css", theme.CSS)
    if os.path.exists(os.path.join(config.ROOT, "favicon.svg")):
        write("favicon.svg", open(os.path.join(config.ROOT, "favicon.svg"), encoding="utf-8").read())
    write("index.html", build_index(games, updated, freshness, recent_drops=recent_drops,
                                    top_sellers=top_sellers, freebies=freebies))
    write("free-games.html", build_free_games(freebies, game_ids, updated, freshness))
    write("compare.html", build_compare(games, updated, freshness, recent_drops_map))
    write("my-games.html", build_my_games(updated, freshness))
    write("shared-games.html", build_shared_games(updated, freshness))
    write("recently-viewed.html", build_recently_viewed(updated, freshness))
    write("pick.html", build_pick(updated, freshness, games))
    write("status.html", build_status(games, updated, freshness, recent_drops=recent_drops))
    write("404.html", build_404(updated, freshness))
    paths = ["index.html", "free-games.html"]

    indexed = {row["appid"]: row for row in index_data}
    for spec in LANDINGS:
        slug = spec["slug"]
        candidates = recent_drops[:120] if slug == "recent-drops" else games
        items = landing_items(spec, candidates)
        total = len(items)
        size = LANDING_PAGE_SIZE if slug in PAGED_LANDINGS else max(total, 1)
        if total > size:
            rows = [indexed[g["appid"]] for g in items]
            if slug == "korean-soon":
                rows = [dict(r, rel=(g["release_date"] if store.upcoming_release_date(g) else "미정"))
                        for r, g in zip(rows, items)]
            write(f"assets/{slug}-sort.json", json.dumps(rows, ensure_ascii=False, separators=(",", ":")))
        for start in range(0, max(total, 1), size):
            number = start // size + 1
            path = landing_path(slug, number)
            write(path, render_landing(spec, items[start:start + size], updated, freshness,
                                       number=number, total=total))
            paths.append(path)

    # 성인 게임 상세는 만들되 사이트맵에 넣지 않는다 (검색에 내보내지 않음)
    shared = SharedScripts(config.SITE_DIR)
    related_index = RelatedIndex(games)
    lastmods: dict[str, str | None] = {}
    groups = {"pages": list(paths), "korean": [], "other": []}
    for g in games:
        rd = recent_drops_map.get(g["appid"])
        write(os.path.join("game", f"{g['appid']}.html"),
              shared.apply(build_detail(g, games, updated, freshness, recent_drop=rd, related_index=related_index)))
        if not g.get("adult"):
            path = f"game/{g['appid']}.html"
            paths.append(path)
            lastmods[path] = content_lastmod(g)
            groups["korean" if g.get("korean") else "other"].append(path)
    for g in software:
        text = shared.apply(build_detail(g, games, updated, freshness, related_index=related_index))
        write(os.path.join("game", f"{g['appid']}.html"),
              text.replace("<head>", '<head>\n<meta name="robots" content="noindex,follow">', 1))

    # sitemap.xml 은 전체 목록 그대로 둔다(네이버 등 기존 제출분). 묶음 파일은 같은 주소를
    # 나눠 담은 것으로, 서치콘솔에 따로 제출해 묶음별 색인 상태를 보는 용도다.
    write("sitemap.xml", build_sitemap(paths, updated, lastmods))
    for group, group_paths in groups.items():
        write(f"sitemap-{group}.xml", build_sitemap(group_paths, updated, lastmods))
    write("robots.txt", build_robots())
    write("llms.txt", build_llms(games))
    # GitHub Pages 가 _ 로 시작하는 경로를 Jekyll 로 처리하지 않게
    open(os.path.join(config.SITE_DIR, ".nojekyll"), "w").close()

    cands = len(store.broadcast_candidates(games))
    demos = sum(1 for g in games if g.get("has_demo") or g.get("app_type") == "demo")
    adult = sum(1 for g in games if g.get("adult"))
    if not config.SITE_URL:
        log.warning("SITE_URL 이 비어 있어 사이트맵/canonical 이 절대 URL 이 아니다 "
                    "(로컬 테스트면 정상, Actions 면 환경변수 확인)")
    write("assets/editorial-picks.json", editorial.generate_picks(games, config.SITE_URL))

    log.info("생성 완료 — 게임 %d개(성인 %d 숨김, 소프트웨어 %d 제외), 추천후보 %d, 데모 %d, "
             "랜딩 %d, 사이트맵 %d개 URL → %s",
             len(games), adult, len(software), cands, demos, len(LANDINGS), len(paths), config.SITE_DIR)
    return 0


if __name__ == "__main__":
    sys.exit(main())
