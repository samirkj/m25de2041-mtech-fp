import json

TEMPLATE = r"""
<style>
__VARS__
* {box-sizing:border-box;}
html, body {margin:0; padding:0; background:transparent; color:var(--text);
  font-family:'Inter',system-ui,-apple-system,'Segoe UI',sans-serif;}
body {padding:0 12px;}
.top {display:flex; align-items:flex-end; justify-content:space-between; gap:24px; flex-wrap:wrap;}
.lbl0 {font-size:13px; color:var(--muted); padding-bottom:4px;}
.sum {text-align:right; transform-origin:right center;}
.cntwrap {display:inline-flex; align-items:center; gap:.28em; font-size:30px; font-weight:600; letter-spacing:-.02em;
  line-height:1.15em; color:var(--cc, #10B981); transition:color .35s ease; font-variant-numeric:tabular-nums;}
.roll {position:relative; display:inline-block; width:.62em; height:1.15em; line-height:1.15em; overflow:hidden; text-align:center;}
.roll span {position:absolute; left:0; right:0; top:0; line-height:1.15em;}
#tot {line-height:1.15em;}
.dots {display:flex; justify-content:flex-end; gap:6px; margin:8px 0 6px;}
.dots i {width:9px; height:9px; border-radius:50%; background:var(--line); transition:background-color .3s ease, transform .3s ease;}
.dots i.on {background:var(--cc); transform:scale(1.15);}
.lbl {display:block; font-size:12px; color:var(--cc, var(--muted)); transition:color .35s ease;}

.sl {position:relative; margin:50px 0 0;}
#bub {position:absolute; top:-38px; left:50%; transform:translateX(-50%);
  min-width:74px; text-align:center; background:linear-gradient(180deg,#FBBF4A,var(--amber)); color:#fff;
  font-size:13px; font-weight:600; letter-spacing:.01em; padding:5px 20px; border-radius:999px;
  box-shadow:0 6px 16px rgba(245,158,11,.40); pointer-events:none; transition:transform .15s ease;}
.sl.drag #bub {transform:translateX(-50%) translateY(-3px) scale(1.06);}
#bud {-webkit-appearance:none; appearance:none; width:100%; height:26px; margin:0; background:transparent;
  cursor:grab; outline:none;}
#bud:active {cursor:grabbing;}
#bud::-webkit-slider-runnable-track {height:8px; border-radius:999px; background:var(--trackbg);}
#bud::-moz-range-track {height:8px; border-radius:999px; background:var(--trackbg);}
#bud::-webkit-slider-thumb {-webkit-appearance:none; appearance:none; width:26px; height:26px; margin-top:-9px;
  border-radius:50%; background:radial-gradient(circle at 35% 30%, #FFD59A, var(--amber)); border:3px solid #fff;
  box-shadow:0 4px 14px rgba(245,158,11,.55), 0 0 0 0 rgba(245,158,11,.30);
  transition:transform .15s ease, box-shadow .2s ease;}
#bud::-moz-range-thumb {box-sizing:border-box; width:26px; height:26px; border-radius:50%;
  background:radial-gradient(circle at 35% 30%, #FFD59A, var(--amber)); border:3px solid #fff;
  box-shadow:0 4px 14px rgba(245,158,11,.55); transition:transform .15s ease, box-shadow .2s ease;}
#bud:hover::-webkit-slider-thumb {transform:scale(1.08);}
#bud:hover::-moz-range-thumb {transform:scale(1.08);}
#bud:active::-webkit-slider-thumb {transform:scale(1.18);
  box-shadow:0 6px 20px rgba(245,158,11,.60), 0 0 0 8px rgba(245,158,11,.18);}
#bud:active::-moz-range-thumb {transform:scale(1.18);
  box-shadow:0 6px 20px rgba(245,158,11,.60), 0 0 0 8px rgba(245,158,11,.18);}
.ticks {position:relative; height:34px; margin:6px 13px 0;}
.tk {position:absolute; top:0; width:1px; height:6px; background:var(--line); transform:translateX(-50%);}
.tk.maj {height:10px; background:var(--muted);}
.tl {position:absolute; top:14px; transform:translateX(-50%); font-size:11px; color:var(--muted);}

.chart {position:relative; padding-left:34px; margin-top:14px;}
.plot {position:relative; height:260px; border-bottom:1px solid var(--line);}
.grid {position:absolute; left:0; right:0; border-top:1px solid var(--line);}
.glab {position:absolute; left:-34px; width:28px; text-align:right; font-size:11px; color:var(--muted);
  transform:translateY(50%);}
.bars {position:absolute; inset:0; display:flex; justify-content:space-around; align-items:flex-end;}
.col {width:11%; max-width:84px; height:100%; display:flex; flex-direction:column; justify-content:flex-end;
  transform-origin:bottom; animation:rise .8s cubic-bezier(.2,.7,.2,1) both; cursor:default;}
.base {background:var(--bar); border-radius:0 0 4px 4px; transition:filter .2s ease;}
.col:hover .base {filter:brightness(1.1);}
.inc {border-radius:6px 6px 0 0; transition:background-color .25s ease;}
.inc.ok {background:var(--okc);}
.inc.no {background:var(--badc);}
.bline {position:absolute; left:0; right:0; border-top:2px dashed var(--warnc); pointer-events:none; z-index:3;}
.bline span {position:absolute; right:0; top:-26px; background:var(--warnc); color:#fff; font-size:11px;
  font-weight:600; padding:3px 9px; border-radius:999px;}
.xlab {display:flex; justify-content:space-around; margin-top:8px; font-size:12px; color:var(--muted);}
.xlab span {width:11%; max-width:84px; text-align:center;}
.legend {display:flex; gap:18px; flex-wrap:wrap; margin-top:14px; font-size:12px; color:var(--muted);}
.legend i {display:inline-block; width:10px; height:10px; border-radius:3px; margin-right:6px; vertical-align:-1px;}
.legend i.dash {height:0; width:14px; border-radius:0; border-top:2px dashed var(--warnc);}
#tip {position:fixed; pointer-events:none; background:var(--card); color:var(--text); border:1px solid var(--line);
  border-radius:10px; padding:8px 11px; font-size:12px; line-height:1.5; box-shadow:0 8px 24px rgba(0,0,0,.18);
  opacity:0; transition:opacity .12s; z-index:10; min-width:150px;}
@keyframes rise {from {transform:scaleY(0);}}
@media (prefers-reduced-motion: reduce) {* {animation:none !important; transition:none !important;}}
</style>

<div class="top">
  <div class="lbl0">Drag the pointer to change the daily budget</div>
  <div class="sum" id="sum">
    <div class="cntwrap"><span class="roll" id="roll"><span>0</span></span><span id="tot"></span></div>
    <div class="dots" id="dots"></div>
    <span class="lbl">days approve a reingest</span>
  </div>
</div>
<div class="sl" id="sl">
  <div id="bub"></div>
  <input type="range" id="bud">
  <div class="ticks" id="ticks"></div>
</div>
<div class="chart">
  <div class="plot" id="plot">
    <div class="bars" id="bars"></div>
    <div class="bline" id="bline"><span id="blabel"></span></div>
  </div>
  <div class="xlab" id="xlab"></div>
</div>
<div class="legend">
  <span><i style="background:var(--bar)"></i>Forecast spend (darker = higher budget)</span>
  <span><i style="background:var(--okc)"></i>Reingest approved</span>
  <span><i style="background:var(--badc)"></i>Reingest deferred</span>
  <span><i class="dash"></i>Daily budget</span>
</div>
<div id="tip"></div>

<script>
var D = __DATA__;
var SCALE = 260 / D.maxv;
var plot = document.getElementById('plot'), bars = document.getElementById('bars'), bline = document.getElementById('bline');
var xlab = document.getElementById('xlab'), tip = document.getElementById('tip'), sl = document.getElementById('sl');
var bud = document.getElementById('bud'), bub = document.getElementById('bub');
var blabel = document.getElementById('blabel'), ticks = document.getElementById('ticks');
var rollEl = document.getElementById('roll'), sum = document.getElementById('sum'), dotsEl = document.getElementById('dots');
var span = D.maxb - D.minb;
bud.min = D.minb; bud.max = D.maxb; bud.step = 0.5; bud.value = D.budget;
document.getElementById('tot').textContent = 'of ' + D.f.length;

function detect() {
  try {
    var a = parent.document.querySelector('.stApp') || parent.document.body;
    var m = getComputedStyle(a).color.match(/[\d.]+/g);
    var lum = (0.2126 * m[0] + 0.7152 * m[1] + 0.0722 * m[2]) / 255;
    document.documentElement.setAttribute('data-t', lum > 0.5 ? 'dark' : 'light');
  } catch (e) {}
}
detect(); setInterval(detect, 300);

[0, 10, 20, 30, 40].forEach(function (v) {
  if (v > 0) {
    var g = document.createElement('div'); g.className = 'grid'; g.style.bottom = (v * SCALE) + 'px';
    plot.insertBefore(g, bars);
  }
  var l = document.createElement('div'); l.className = 'glab'; l.style.bottom = (v * SCALE) + 'px';
  l.textContent = '$' + v; plot.appendChild(l);
});

var incs = [], dots = [];
D.f.forEach(function (f, i) {
  var c = document.createElement('div'); c.className = 'col'; c.style.animationDelay = (i * 0.06) + 's';
  var inc = document.createElement('div'); inc.className = 'inc'; inc.style.height = (D.c * SCALE) + 'px';
  var base = document.createElement('div'); base.className = 'base'; base.style.height = (f * SCALE) + 'px';
  c.appendChild(inc); c.appendChild(base); bars.appendChild(c); incs.push(inc);
  c.addEventListener('mousemove', function (e) { showTip(e, i); });
  c.addEventListener('mouseleave', function () { tip.style.opacity = 0; });
  var s = document.createElement('span'); s.textContent = D.days[i]; xlab.appendChild(s);
  var d = document.createElement('i'); dotsEl.appendChild(d); dots.push(d);
});

for (var v = D.minb; v <= D.maxb; v++) {
  var maj = ((v - D.minb) % 6 === 0);
  var t = document.createElement('div'); t.className = 'tk' + (maj ? ' maj' : '');
  t.style.left = ((v - D.minb) / span * 100) + '%'; ticks.appendChild(t);
  if (maj) {
    var l = document.createElement('div'); l.className = 'tl'; l.style.left = t.style.left;
    l.textContent = '$' + v; ticks.appendChild(l);
  }
}

function fmt(b) { return '$' + (Math.round(b * 10) / 10).toString(); }
function shade(t) { return 'hsl(224,' + (95 - 7 * t).toFixed(1) + '%,' + (84 - 42 * t).toFixed(1) + '%)'; }
function countColor(n) {
  var t = n / D.f.length;
  return 'hsl(' + (150 - 126 * t).toFixed(0) + ',' + (58 + 34 * t).toFixed(0) + '%,' + (64 - 20 * t).toFixed(0) + '%)';
}

var target = D.budget, cur = D.budget, raf = null, last = null;
var curSpan = rollEl.firstElementChild;

function setCount(n, prev) {
  sum.style.setProperty('--cc', countColor(n));
  if (prev === null || prev === n) { curSpan.textContent = n; return; }
  Array.prototype.slice.call(rollEl.children).forEach(function (c) { if (c !== curSpan) c.remove(); });
  var up = n > prev, old = curSpan, nw = document.createElement('span');
  nw.textContent = n; rollEl.appendChild(nw); curSpan = nw;
  var opts = {duration: 280, easing: 'cubic-bezier(.2,.7,.2,1)', fill: 'both'};
  nw.animate([{transform: 'translateY(' + (up ? '100%' : '-100%') + ')', opacity: 0},
              {transform: 'translateY(0)', opacity: 1}], opts);
  var a = old.animate([{transform: 'translateY(0)', opacity: 1},
                       {transform: 'translateY(' + (up ? '-100%' : '100%') + ')', opacity: 0}], opts);
  a.onfinish = function () { old.remove(); };
  sum.animate([{transform: 'scale(1)'}, {transform: 'scale(1.06)'}, {transform: 'scale(1)'}],
              {duration: 300, easing: 'ease-out'});
}

function render(c) {
  var t = (c - D.minb) / span, col = shade(t);
  document.documentElement.style.setProperty('--bar', col);
  var stop = 'calc(13px + (100% - 26px) * ' + t.toFixed(4) + ')';
  bud.style.setProperty('--trackbg', 'linear-gradient(90deg,' + shade(0) + ' 0%,' + col + ' ' + stop +
    ',var(--line) ' + stop + ',var(--line) 100%)');
  bline.style.bottom = (c * SCALE) + 'px';
}

function decisions(b) {
  var ok = 0;
  D.f.forEach(function (f, i) {
    var a = (f + D.c) <= b; if (a) ok++;
    incs[i].className = 'inc ' + (a ? 'ok' : 'no');
    dots[i].className = a ? 'on' : '';
  });
  setCount(ok, last);
  last = ok;
}

function setBubble(b) {
  bub.textContent = fmt(b);
  blabel.textContent = 'Budget ' + fmt(b);
  var W = sl.clientWidth, bw = bub.offsetWidth, p = (b - D.minb) / span;
  var x = 13 + (W - 26) * p;
  x = Math.max(bw / 2, Math.min(W - bw / 2, x));
  bub.style.left = x + 'px';
}

function frame() {
  cur += (target - cur) * 0.2;
  if (Math.abs(target - cur) < 0.005) cur = target;
  render(cur);
  raf = (cur !== target) ? requestAnimationFrame(frame) : null;
}

bud.addEventListener('input', function () {
  target = parseFloat(bud.value);
  setBubble(target); decisions(target);
  if (!raf) raf = requestAnimationFrame(frame);
});
bud.addEventListener('pointerdown', function () { sl.classList.add('drag'); });
window.addEventListener('pointerup', function () { sl.classList.remove('drag'); });
window.addEventListener('resize', function () { setBubble(target); });
window.addEventListener('load', function () { setBubble(target); });

setBubble(target); decisions(target); render(cur);

function showTip(e, i) {
  var f = D.f[i], tot = f + D.c, b = parseFloat(bud.value), a = tot <= b;
  tip.innerHTML = '<b>' + D.days[i] + '</b><br>Forecast $' + f.toFixed(2) + '<br>With reingest $' + tot.toFixed(2) +
    '<br><span style="color:' + (a ? 'var(--okc)' : 'var(--badc)') + '">' + (a ? 'Approved' : 'Deferred, over budget') + '</span>';
  tip.style.opacity = 1;
  var x = e.clientX + 14, y = e.clientY - 10, w = tip.offsetWidth;
  if (x + w > window.innerWidth - 8) x = e.clientX - w - 14;
  tip.style.left = x + 'px'; tip.style.top = y + 'px';
}
</script>
"""


def build_chart_html(forecast, days, reingest_cost, budget, palettes):
    keys = ("text", "muted", "line", "card", "accent")

    def block(p):
        return "".join(f"--{k}:{p[k]};" for k in keys)

    vars_css = (":root{" + block(palettes["light"]) + "--okc:#10B981;--badc:#F43F5E;--amber:#F59E0B;--warnc:#F59E0B;--bar:#3B6CFF;}"
                + "@media (prefers-color-scheme: dark){:root:not([data-t=\"light\"]){" + block(palettes["dark"]) + "}}"
                + ":root[data-t=\"dark\"]{" + block(palettes["dark"]) + "}")
    data = {"f": [round(float(x), 2) for x in forecast], "days": list(days), "c": round(float(reingest_cost), 2),
            "budget": float(budget), "minb": 28, "maxb": 40, "maxv": 44}
    return TEMPLATE.replace("__VARS__", vars_css).replace("__DATA__", json.dumps(data))