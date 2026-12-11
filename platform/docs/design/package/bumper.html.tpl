<!doctype html><html><head><meta charset="utf-8"><style>
@font-face { font-family: "InterD"; src: url("file:///usr/share/fonts/opentype/inter/InterDisplay-SemiBold.otf"); }
@font-face { font-family: "C66"; src: local("Helvetica Neue"), url("file:///usr/share/fonts/opentype/inter/Inter-Regular.otf"); }
html, body { margin: 0; width: 1920px; height: 1080px; overflow: hidden; background: transparent; }
:root { --e: cubic-bezier(.16,1,.3,1); --ein: cubic-bezier(.7,0,.84,0); --red: #e53935; }
.vig { position: absolute; inset: 0; background: radial-gradient(ellipse at center, rgba(0,0,0,.15) 30%, rgba(0,0,0,.7) 100%);
  opacity: 0; animation: f .8s var(--e) 0s both, o .6s ease-in 7.2s forwards; }
.mark { position: absolute; left: 50%; top: 42%; width: 260px; transform: translate(-50%,-50%) scale(.9); opacity: 0;
  filter: drop-shadow(0 0 24px rgba(0,0,0,.5)); animation: m 1.1s var(--e) .3s both, mo .5s var(--ein) 7s forwards; }
.rule { position: absolute; left: 50%; top: 59%; width: 360px; height: 2px; margin-left: -180px; background: var(--red);
  transform: scaleX(0); animation: r .8s var(--e) .8s both, ro .4s var(--ein) 6.9s forwards; }
.line { position: absolute; left: 0; right: 0; top: 63%; text-align: center; overflow: hidden; }
.line span { display: inline-block; font: 40px/1.2 C66; letter-spacing: .045em; text-transform: uppercase; color: #f4f1ea; transform: translateY(120%);
  text-shadow: 0 0 14px rgba(0,0,0,.6); animation: u .7s var(--e) 1.1s both, d .35s var(--ein) 6.8s forwards; }
@keyframes f { to { opacity: 1; } } @keyframes o { from { opacity: 1; } to { opacity: 0; } }
@keyframes m { to { opacity: 1; transform: translate(-50%,-50%) scale(1); } }
@keyframes mo { from { opacity: 1; transform: translate(-50%,-50%) scale(1); } to { opacity: 0; transform: translate(-50%,-56%) scale(1); } }
@keyframes r { to { transform: scaleX(1); } } @keyframes ro { from { transform: scaleX(1); } to { transform: scaleX(0); } }
@keyframes u { to { transform: translateY(0); } } @keyframes d { from { transform: translateY(0); } to { transform: translateY(120%); } }
</style></head><body><div class="vig"></div><img class="mark" src="logo.png">
<div class="line"><span>@@LINE@@</span></div></body></html>
