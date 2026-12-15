"""Compact ADL-style static console, using shared portfolio design tokens."""

DASHBOARD_CSS = """
* {box-sizing:border-box}
body {margin:0;background:var(--sk-bg);color:var(--sk-text);font:15px/1.5 var(--sk-font)}
main {max-width:var(--sk-max);margin:auto;padding:28px 18px 52px}
a {color:#a4b6ff;text-underline-offset:3px}
h1,h2,h3,p {margin:0}
h1 {font-size:clamp(27px,4vw,36px);letter-spacing:-.035em;line-height:1.2}
h2 {font-size:16px;line-height:1.4;margin:0 0 12px}
.lede,.caption,.subtle {color:var(--sk-muted)}
.lede {margin-top:4px;font-size:14px}
.heading {display:flex;gap:16px;justify-content:space-between;align-items:flex-start;margin-bottom:19px}
.scan {display:flex;align-items:center;flex-wrap:wrap;gap:8px;justify-content:flex-end;font-size:12px}
.chip {display:inline-flex;align-items:center;gap:6px;border:1px solid #2b3a54;border-radius:999px;padding:3px 9px;
  font-size:12px;font-weight:620;line-height:1.4;white-space:nowrap;color:#b9c7de;background:#17243b}
.chip.good {color:#7be1b3;background:#103329;border-color:#21503f}
.chip.warn {color:#f2ce7e;background:#322a1b;border-color:#57452a}
.chip.quiet {color:#b8c5d7;background:#182034;border-color:#2b3850}
.dot {display:inline-block;background:currentColor;width:7px;height:7px;border-radius:50%}
.kpis,.flow {display:grid;gap:12px}
.kpis {grid-template-columns:repeat(4,minmax(0,1fr))}
.card,.repositories {background:#121c2d;border:1px solid #26334a;border-radius:12px;padding:17px;min-width:0}
.kpi {min-height:151px;display:flex;flex-direction:column;gap:7px}
.kpi-head {display:flex;gap:9px;align-items:center;color:#c1ccde;font-size:13px;font-weight:620}
.tile-icon {display:grid;place-items:center;background:#293157;color:#b4baff;border-radius:10px;
 width:36px;height:36px;flex:none;font-size:19px;line-height:1}
.tile-icon.green {background:#14372f;color:#5fdda0}
.tile-icon.blue {background:#203552;color:#8caeff}
.tile-icon.purple {background:#33294e;color:#bbacff}
.value {display:block;font-weight:750;font-size:33px;line-height:1.2;letter-spacing:-.03em}
.caption {font-size:12px;line-height:1.5;overflow-wrap:anywhere}
.kpi .caption {margin-top:auto}
.bar {height:7px;margin:4px 0;border-radius:8px;background:#27354c;overflow:hidden}
.bar span {height:100%;display:block;background:#37d58b;border-radius:8px}
.overview {display:grid;grid-template-columns:minmax(0,3fr) minmax(225px,1fr);gap:12px;margin-top:12px}
.flow {grid-template-columns:repeat(4,minmax(0,1fr));gap:14px;align-items:stretch}
.step {position:relative;display:flex;flex-direction:column;gap:9px;padding:12px;background:#17243c;
  border:1px solid #2b3a56;border-radius:10px;min-height:130px}
.step:not(:last-child)::after {content:"›";position:absolute;right:-13px;top:48%;color:#91a1bd;font-size:19px}
.step h3 {font-size:13px;overflow-wrap:anywhere}
.step .value {font-size:27px}
.step.pending {color:#c1cbdb;background:#111a29;border-style:dashed}
.check {padding:10px 0;border-top:1px solid #29354b;display:grid;grid-template-columns:auto 1fr;gap:8px}
.check:first-of-type {border:0;padding-top:2px}
.check .indicator {font-size:15px;color:#5fdda0;line-height:1.4}
.check strong {font-size:13px}
.check .unknown {color:#b3bfd1}
.simulation {margin-top:12px}
.sim-cells {display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px;margin:10px 0}
.sim-cell {padding:10px 12px;border:1px solid #293a56;background:#17243c;border-radius:9px}
.sim-cell strong {font-size:23px;display:block;letter-spacing:-.02em}
.reason-line {display:flex;flex-wrap:wrap;gap:7px;margin-top:9px}
.repositories {margin-top:16px;padding:0;overflow:hidden}
.repo-heading {display:flex;gap:14px;justify-content:space-between;align-items:center;padding:16px}
.repo-heading h2 {margin:0}
.empty-note {margin:0 16px 14px;padding:10px 12px;border:1px solid #4b4030;background:#292519;
  color:#ead6a1;border-radius:8px;font-size:13px}
.repo-columns,.repo summary {display:grid;grid-template-columns:minmax(0,1.7fr) minmax(58px,.45fr)
 minmax(70px,.45fr) minmax(76px,.8fr) 18px;gap:12px;align-items:center;padding:11px 16px}
.repo-columns {border-top:1px solid #26334a;background:#101929;color:#98a9c3;font-size:11px;font-weight:700;
 letter-spacing:.04em;text-transform:uppercase}
.repo {border-top:1px solid #25334a}
.repo summary {list-style:none;cursor:pointer;font-size:13px;font-weight:600}
.repo summary::-webkit-details-marker {display:none}
.repo summary:hover,.repo[open] summary {background:#19263c}
.repo-name {display:flex;align-items:center;gap:8px;min-width:0;overflow-wrap:anywhere}
.repo-icon {color:#93aaff;font-size:16px;flex:none}
.repo-num {font-variant-numeric:tabular-nums}
.repo-bar {display:flex;align-items:center;gap:7px;color:#a3b0c5;font-size:11px;font-weight:500}
.repo-bar .bar {flex:1;min-width:20px}
.chevron {text-align:center;color:#9caac0;transition:transform .15s}
.repo[open] .chevron {transform:rotate(90deg)}
.issues {border-top:1px solid #25334a;padding:0 16px 8px;background:#0d1625}
.issue {display:grid;grid-template-columns:minmax(0,2fr) minmax(110px,1fr) minmax(100px,1fr);
 gap:12px;padding:12px 0;border-bottom:1px solid #25334a;align-items:start}
.issue:last-child {border-bottom:0}
.issue a {font-size:13px;font-weight:650;color:#dce6ff;text-decoration:none;overflow-wrap:anywhere}
.issue a:hover {text-decoration:underline;color:#a4b6ff}
.issue-number {font-size:11px;color:#a3b0c5;font-weight:400;margin-right:6px}
.labels {display:flex;flex-wrap:wrap;gap:5px}
.labels span {font-size:11px;border:1px solid #334566;border-radius:6px;padding:2px 6px;color:#b8c8e2;
 background:#17243c;overflow-wrap:anywhere;max-width:100%}
.issue-state {display:flex;flex-direction:column;align-items:flex-start;gap:4px}
.rules {padding:10px 16px;border-top:1px solid #25334a;color:#a3b0c5;font-size:12px}
:focus-visible {outline:2px solid #9bb2ff;outline-offset:2px;border-radius:6px}
@media(max-width:880px) {
 .overview {grid-template-columns:1fr}
 .kpis {grid-template-columns:repeat(2,minmax(0,1fr))}
 .heading {flex-direction:column;gap:10px}
 .scan {justify-content:flex-start}
}
@media(max-width:600px) {
 main {padding:18px 12px 32px}
 .card {padding:12px}
 .flow {grid-template-columns:repeat(2,minmax(0,1fr))}
 .step:nth-child(2)::after {display:none}
 .value {font-size:28px}
 .repo-columns,.repo summary {grid-template-columns:minmax(0,1fr) 45px 60px 16px;gap:7px;padding:10px 12px}
 .repo-progress {display:none}
 .issues {padding:0 12px}
 .issue {grid-template-columns:1fr;gap:6px}
 .issue-state {flex-direction:row;flex-wrap:wrap;align-items:center}
 .repo-heading {align-items:flex-start;flex-direction:column;gap:6px;padding:12px}
 .sim-cells {gap:6px}
 .sim-cell {padding:8px}
}
@media(max-width:350px) {.kpis,.flow,.sim-cells{grid-template-columns:1fr}.step::after{display:none}}
"""
