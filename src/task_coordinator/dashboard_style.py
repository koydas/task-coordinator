"""Presentation for the static read-only dashboard (shared ADL-inspired palette)."""

DASHBOARD_CSS = """
* { box-sizing: border-box; }
body { margin: 0; background: var(--sk-bg); color: var(--sk-text); font: 15px/1.5 var(--sk-font); }
main { max-width: var(--sk-max); padding: 28px 16px 48px; margin: auto; }
a { color: #a4b6ff; text-underline-offset: 3px; }
h1, h2, h3, p { margin: 0; }
h1 { font-size: clamp(26px, 4vw, 36px); letter-spacing: -.035em; }
h2 { font-size: 16px; margin: 0 0 12px; }
.lede, .meta, .caption { color: var(--sk-muted); }
.lede { margin-top: 4px; }
.meta { display: flex; flex-wrap: wrap; gap: 8px 18px; font-size: 12px; margin: 14px 0 18px; }
.meta strong { color: #4adea0; }
.kpis, .flow { display: grid; gap: 12px; }
.kpis { grid-template-columns: repeat(4, minmax(0, 1fr)); }
.card { background: #131e31; border: 1px solid #24314a; border-radius: 12px; padding: 18px; min-width: 0; }
.kpi { min-height: 148px; }
.kpi-head { display: flex; gap: 9px; align-items: center; color: #bfcbdd; font-size: 13px; font-weight: 600; }
.tile-icon { display: grid; place-items: center; background: #242f53; color: #9aaaff; border-radius: 10px;
  width: 36px; height: 36px; flex: none; font-size: 18px; }
.value { display: block; font-weight: 750; font-size: 32px; line-height: 1.28; margin: 10px 0 5px; }
.caption { font-size: 12px; overflow-wrap: anywhere; }
.bar { height: 7px; margin: 12px 0; border-radius: 5px; background: #27354c; overflow: hidden; }
.bar span { height: 100%; display: block; background: #37d58b; border-radius: 5px; }
.overview { display: grid; grid-template-columns: minmax(0, 3fr) minmax(240px, 1fr); gap: 12px; margin-top: 12px; }
.flow { grid-template-columns: repeat(4, minmax(0,1fr)); }
.step { padding: 13px; background: #17243c; border: 1px solid #2a3956; border-radius: 10px; min-height: 144px; }
.step h3 { font-size: 13px; overflow-wrap: anywhere; }
.step .value { font-size: 26px; }
.step.pending { color: #b8c5d7; background: #111b2b; border-style: dashed; }
.check { padding: 9px 0; border-top: 1px solid #25334b; }
.check:first-of-type { border: 0; }
.check strong { color: #47d89d; font-size: 12px; }
.check .unknown { color: #b3bfd1; }
section.items { margin-top: 18px; }
details.repo { margin: 9px 0; background: #131e31; border: 1px solid #24314a; border-radius: 10px; }
.repo summary { cursor:pointer; padding: 12px 16px; font-weight: 650; overflow-wrap: anywhere; }
.repo ul { list-style: none; padding: 0 16px 10px; margin: 0; }
.repo li { padding: 10px 0; border-top: 1px solid #28344b; overflow-wrap: anywhere; }
.match { color: #4adea0; font-size: 12px; margin-left: 8px; }
.unmatched { color: #b3bfd1; font-size: 12px; margin-left: 8px; }
@media(max-width: 880px) { .overview {grid-template-columns:1fr;} .kpis {grid-template-columns:repeat(2,minmax(0,1fr));} }
@media(max-width: 540px) { .card {padding:12px;} .flow {grid-template-columns:repeat(2,minmax(0,1fr));} .value {font-size:27px;} }
@media(max-width: 350px) { .kpis,.flow {grid-template-columns:1fr;} }
:focus-visible { outline: 2px solid #a4b6ff; outline-offset: 3px; }
"""
