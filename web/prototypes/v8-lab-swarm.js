// v8 swarm LAB copy (v8-lab.html): tape-measure steps shape, solid plan variants, galaxy modes.
// v8 swarm: GPU particle field with additive HDR accumulation and a soft radial bloom.
// Shapes (ring, plan, steps, spiral, dim) are evaluated in the vertex shader and blended by weights.
import * as THREE from "../vendor/three/build/three.module.min.js";

const SHAPES = ["ring", "plan", "steps", "spiral", "dim", "frame"];

const NOISE = /* glsl */ `
vec3 mod289(vec3 x){return x-floor(x*(1./289.))*289.;}
vec4 mod289(vec4 x){return x-floor(x*(1./289.))*289.;}
vec4 permute(vec4 x){return mod289(((x*34.)+1.)*x);}
vec4 taylorInvSqrt(vec4 r){return 1.79284291400159-.85373472095314*r;}
float snoise(vec3 v){
  const vec2 C=vec2(1./6.,1./3.);const vec4 D=vec4(0.,.5,1.,2.);
  vec3 i=floor(v+dot(v,C.yyy));vec3 x0=v-i+dot(i,C.xxx);
  vec3 g=step(x0.yzx,x0.xyz);vec3 l=1.-g;vec3 i1=min(g.xyz,l.zxy);vec3 i2=max(g.xyz,l.zxy);
  vec3 x1=x0-i1+C.xxx;vec3 x2=x0-i2+C.yyy;vec3 x3=x0-D.yyy;
  i=mod289(i);
  vec4 p=permute(permute(permute(i.z+vec4(0.,i1.z,i2.z,1.))+i.y+vec4(0.,i1.y,i2.y,1.))+i.x+vec4(0.,i1.x,i2.x,1.));
  float n_=.142857142857;vec3 ns=n_*D.wyz-D.xzx;
  vec4 j=p-49.*floor(p*ns.z*ns.z);vec4 x_=floor(j*ns.z);vec4 y_=floor(j-7.*x_);
  vec4 x=x_*ns.x+ns.yyyy;vec4 y=y_*ns.x+ns.yyyy;vec4 h=1.-abs(x)-abs(y);
  vec4 b0=vec4(x.xy,y.xy);vec4 b1=vec4(x.zw,y.zw);
  vec4 s0=floor(b0)*2.+1.;vec4 s1=floor(b1)*2.+1.;vec4 sh=-step(h,vec4(0.));
  vec4 a0=b0.xzyw+s0.xzyw*sh.xxyy;vec4 a1=b1.xzyw+s1.xzyw*sh.zzww;
  vec3 p0=vec3(a0.xy,h.x);vec3 p1=vec3(a0.zw,h.y);vec3 p2=vec3(a1.xy,h.z);vec3 p3=vec3(a1.zw,h.w);
  vec4 norm=taylorInvSqrt(vec4(dot(p0,p0),dot(p1,p1),dot(p2,p2),dot(p3,p3)));
  p0*=norm.x;p1*=norm.y;p2*=norm.z;p3*=norm.w;
  vec4 m=max(.6-vec4(dot(x0,x0),dot(x1,x1),dot(x2,x2),dot(x3,x3)),0.);m=m*m;
  return 42.*dot(m*m,vec4(dot(p0,x0),dot(p1,x1),dot(p2,x2),dot(p3,x3)));
}
// 2D curl of a noise potential: divergence-free, so the flow stays laminar
vec2 curl(vec2 p,float t){
  float e=.05;
  float a=snoise(vec3(p.x,p.y+e,t)),b=snoise(vec3(p.x,p.y-e,t));
  float c=snoise(vec3(p.x+e,p.y,t)),d=snoise(vec3(p.x-e,p.y,t));
  return vec2(a-b,-(c-d))/(2.*e);
}`;

const VERT = /* glsl */ `
attribute vec4 aSeed;   // x: angle, y: strand, z: radial, w: size/brightness
attribute vec2 aPlan;   // floor-plan sample, centred, longest side = 1
attribute vec2 aTape;   // tape-measure sample, centred, longest side = 1
uniform float uTapeMode, uGalMode;
uniform vec2 uRes; uniform float uTime, uDpr, uIntro, uAgit, uGain;
uniform float uW[6];    // ring, plan, steps, spiral, dim, frame
uniform vec3 uGalAt;    // galaxy centre x, y, scale
uniform vec4 uFrame;    // demo panel: x, y (bottom-left), w, h
uniform float uFlow, uPulse;
uniform vec2 uMouse;
uniform vec4 uRing;     // cx, cy, rx, ry
uniform vec3 uPlanAt;   // cx, cy, scale
uniform vec3 uSideAt;   // steps/spiral centre x, y, scale
varying vec3 vCol; varying float vA;
${NOISE}
float hash(vec2 p){ return fract(sin(dot(p,vec2(127.1,311.7)))*43758.5453); }
vec2 gauss(vec2 s){ // two normal samples from two uniforms (Box-Muller)
  float r=sqrt(-2.*log(max(s.x,1e-4))); return r*vec2(cos(6.2831853*s.y),sin(6.2831853*s.y)); }
vec3 ramp(float k){ // k: 0 = bottom-left, 1 = top-right
  vec3 cyan=vec3(.22,.74,.97), blue=vec3(.15,.39,.92), mag=vec3(.85,.27,.94), fire=vec3(1.,.37,.10);
  vec3 c=mix(cyan,blue,smoothstep(.0,.22,k));
  c=mix(c,mag,smoothstep(.25,.52,k));
  return mix(c,fire,smoothstep(.55,.82,k));
}
void main(){
  float t=uTime; float TAU=6.2831853;
  float th=aSeed.x*TAU;
  float strand=floor(aSeed.y*14.)/14.;
  vec2 dir=vec2(cos(th),sin(th));

  // ring: 14 braided strands; each wanders on its own noise so they cross, and crossings burn white
  float R=min(uRing.z,uRing.w);
  float rn=snoise(vec3(dir*1.4,t*.11+strand*1.3));
  float bulge=.5+.8*(snoise(vec3(dir*.9,t*.07+3.))*.5+.5);
  float T=R*.16*bulge*(1.+uAgit*.6);
  float wander=snoise(vec3(dir*1.9,t*.13+strand*2.7));
  float off=((strand-.5)*.55+wander*.75)*T;
  float fine=snoise(vec3(dir*6.,t*.25+strand*5.));
  float halo=(aSeed.z-.5)*(aSeed.z-.5)*4.*sign(aSeed.z-.5); // most particles hug the strand core
  float rr=1.+off/R+rn*.035+fine*.006+halo*.012*(1.+aSeed.w);
  rr=mix(.04,rr,uIntro);
  vec2 ring=uRing.xy+dir*rr*uRing.zw;
  ring+=curl(dir*1.2+strand*.4,t*.15)*R*.018;

  // plan: perimeter samples with a slow shimmer along the walls
  vec2 plan=uPlanAt.xy+aPlan*uPlanAt.z;
  plan+=curl(aPlan*6.,t*.3)*.22+(aSeed.zw-.5)*1.4;

  // steps: three nested orbits, one per step
  float j=floor(aSeed.y*3.);
  float sr=uSideAt.z*(.32+j*.24)*(1.+.08*snoise(vec3(dir*2.,t*.2+j)));
  float sa=th+t*(.18-j*.05);
  vec2 steps=uSideAt.xy+vec2(cos(sa)*1.35,sin(sa)*.48)*sr+(aSeed.zw-.5)*3.;
  // tape measure: static, a faint shimmer keeps the points alive
  vec2 tape=uSideAt.xy+aTape*uSideAt.z*1.45+curl(aTape*8.,t*.2)*.5+(aSeed.zw-.5)*1.2;
  steps=mix(steps,tape,uTapeMode);

  // spiral galaxy: two arms with log-spiral winding
  float d=pow(aSeed.z,.65);
  float ga=d*8.5+step(.5,aSeed.y)*3.14159+t*.05+snoise(vec3(d*3.,aSeed.y*3.,t*.1))*.35;
  vec2 spiral=uGalAt.xy+vec2(cos(ga),sin(ga)*.62)*d*uGalAt.z*1.15+curl(vec2(d*4.,aSeed.y*4.),t*.12)*d*10.;
  // modes 1-2: a real-looking disc galaxy. Populations: bulge, arms, diffuse disc. Inner stars orbit faster.
  float pop=hash(aSeed.xy), pid=hash(aSeed.yz+3.1);
  vec2 g2=gauss(vec2(hash(aSeed.zw+1.7),hash(aSeed.xw+5.3)));
  vec2 gp; float galK=0.; // galK: 0 core .. 1 outer arm, drives colour
  float barred=step(1.5,uGalMode);
  float arms=mix(2.,2.,barred), wind=mix(3.2,2.6,barred);
  if(pop<.2){ // bulge: dense gaussian core, stretched into a bar in mode 2
    gp=g2*vec2(mix(.075,.16,barred),mix(.075,.05,barred));
    galK=0.;
  } else if(pop<.9){ // arms: log spirals with scatter widening outward
    float rr=mix(.12,1.,pow(hash(aSeed.xz+9.1),.85));
    float r0=mix(.1,.2,barred);
    rr=max(rr,r0);
    float arm=floor(pid*arms);
    float a=arm*TAU/arms+wind*log(rr/r0);
    float sc=.03+.09*rr;
    gp=vec2(cos(a),sin(a))*rr+g2*sc;
    galK=rr;
  } else { // diffuse disc and outer haze
    float rr=sqrt(hash(aSeed.yw+2.2))*1.15;
    float a=pid*TAU;
    gp=vec2(cos(a),sin(a))*rr; galK=.6+rr*.3;
  }
  float gr=length(gp);
  float rot=t*.22/(.25+gr*2.); // differential rotation
  gp=mat2(cos(rot),sin(rot),-sin(rot),cos(rot))*gp;
  gp.y*=.5; // inclined disc
  gp=mat2(cos(.42),sin(.42),-sin(.42),cos(.42))*gp; // tilt on the page
  vec2 gal=uGalAt.xy+gp*uGalAt.z*1.35;
  spiral=mix(spiral,gal,step(.5,uGalMode));

  // dim: one wide, slow ring framing the reading sections
  float DR=length(uRes)*.52;
  vec2 dim=uRes*.5+dir*DR*(1.+rn*.05+(strand-.5)*.14);

  // frame: the swarm runs along the demo panel's border; a budget change pulses it
  float FW=uFrame.z, FH=uFrame.w, L=2.*(FW+FH);
  float u=fract(aSeed.x+uFlow*(.6+strand*.8))*L;
  vec2 fp, fn;
  if(u<FW){fp=vec2(u,0.);fn=vec2(0.,-1.);}
  else if(u<FW+FH){fp=vec2(FW,u-FW);fn=vec2(1.,0.);}
  else if(u<2.*FW+FH){fp=vec2(FW-(u-FW-FH),FH);fn=vec2(0.,1.);}
  else{fp=vec2(0.,FH-(u-2.*FW-FH));fn=vec2(-1.,0.);}
  float fw=snoise(vec3(fp*.01,t*.3+strand*2.));
  vec2 frame=uFrame.xy+fp+fn*(((strand-.5)*10.+fw*9.+halo*5.)*(1.+uPulse*2.5)+uPulse*14.);
  vec2 p=ring*uW[0]+plan*uW[1]+steps*uW[2]+spiral*uW[3]+dim*uW[4]+frame*uW[5];
  float settled=max(max(max(uW[0],uW[1]),max(uW[2],uW[3])),max(uW[4],uW[5]));
  // mid-morph the field turns fluid: a curl gust that fades as a shape settles
  p+=curl(p/uRes.y*2.5,t*.2)*uRes.y*.06*(1.-settled)*4.;

  // cursor bulges the field outward
  vec2 mv=p-uMouse; float f=exp(-dot(mv,mv)/(2.*150.*150.));
  p+=normalize(mv+1e-4)*f*46.;

  // colour from the angle around the current shape centre: continuous gradient, never per-particle random
  vec2 c=uRing.xy*(uW[0]+uW[4])+uPlanAt.xy*uW[1]+uSideAt.xy*uW[2]+uGalAt.xy*uW[3]+(uFrame.xy+uFrame.zw*.5)*uW[5];
  vec2 q=normalize(p-c+1e-4);
  float k=dot(q,normalize(vec2(.62,.78)))*.5+.5;
  vCol=ramp(k);
  if(uGalMode>.5){ // galaxy palette: warm core, blue-white arms, magenta knots, all fading with radius
    vec3 core=vec3(1.,.78,.5), arm=vec3(.42,.62,1.), knot=vec3(1.,.35,.75);
    vec3 gc=mix(core,arm,smoothstep(.08,.45,galK));
    gc=mix(gc,knot,step(.93,hash(aSeed.wx))*step(.25,galK)*step(pop,.9)*step(.2,pop));
    vCol=mix(vCol,gc,uW[3]);
  }
  vA=(.5+.9*aSeed.w)*uGain*mix(1.,.55,uW[1])*(1.+uPulse*uW[5]*1.5);
  if(uGalMode>.5) vA*=mix(1.,mix(1.5,.55,smoothstep(0.,1.,galK)),uW[3]);

  gl_PointSize=(1.1+aSeed.w*1.5)*uDpr;
  gl_Position=vec4(p/uRes*2.-1.,0.,1.);
}`;

const FRAG = /* glsl */ `
varying vec3 vCol; varying float vA;
void main(){
  vec2 d=gl_PointCoord-.5; float r2=dot(d,d)*4.;
  float a=exp(-r2*3.)*vA;
  gl_FragColor=vec4(vCol*a,1.);
}`;

const QUAD_V = `varying vec2 vUv; void main(){ vUv=position.xy*.5+.5; gl_Position=vec4(position.xy,0.,1.); }`;
const BLUR_F = /* glsl */ `
uniform sampler2D tSrc; uniform vec2 uDir; varying vec2 vUv;
void main(){
  vec3 s=texture2D(tSrc,vUv).rgb*.2270270270;
  s+=(texture2D(tSrc,vUv+uDir*1.3846153846).rgb+texture2D(tSrc,vUv-uDir*1.3846153846).rgb)*.3162162162;
  s+=(texture2D(tSrc,vUv+uDir*3.2307692308).rgb+texture2D(tSrc,vUv-uDir*3.2307692308).rgb)*.0702702703;
  gl_FragColor=vec4(s,1.);
}`;
const FINAL_F = /* glsl */ `
uniform sampler2D tScene, tBloomA, tBloomB; varying vec2 vUv;
void main(){
  vec3 hdr=texture2D(tScene,vUv).rgb+texture2D(tBloomA,vUv).rgb*1.5+texture2D(tBloomB,vUv).rgb*1.1;
  // overexposed cores bleed toward warm white
  float lum=dot(hdr,vec3(.3,.5,.2));
  hdr+=vec3(1.,.86,.7)*max(lum-1.2,0.)*.35;
  vec3 col=1.-exp(-hdr*1.9);
  col+=vec3(.012,.012,.02);
  gl_FragColor=vec4(col,1.);
}`;

export function createSwarm(canvas, { reduce, count, contained = false }) {
  let renderer;
  try { renderer = new THREE.WebGLRenderer({ canvas, antialias: false, powerPreference: "high-performance" }); }
  catch { return null; }
  if (!renderer.capabilities.isWebGL2) return null;
  renderer.setClearColor(0x000000, 1);
  renderer.autoClear = true;

  const N = count;
  const seed = new Float32Array(N * 4), planA = new Float32Array(N * 2);
  for (let i = 0; i < N * 4; i++) seed[i] = Math.random();
  const geo = new THREE.BufferGeometry();
  geo.setAttribute("position", new THREE.BufferAttribute(new Float32Array(N * 3), 3));
  geo.setAttribute("aSeed", new THREE.BufferAttribute(seed, 4));
  const planAttr = new THREE.BufferAttribute(planA, 2);
  geo.setAttribute("aPlan", planAttr);
  const tapeA = new Float32Array(N * 2), tapeAttr = new THREE.BufferAttribute(tapeA, 2);
  geo.setAttribute("aTape", tapeAttr);
  // particles sorted by ring angle receive plan samples in perimeter order, so the ring unrolls onto the walls
  const byAngle = [...Array(N).keys()].sort((a, b) => seed[a * 4] - seed[b * 4]);

  const U = {
    uRes: { value: new THREE.Vector2(1, 1) }, uTime: { value: 0 }, uDpr: { value: 1 }, uIntro: { value: reduce ? 1 : 0 },
    uAgit: { value: 0 }, uGain: { value: 1 }, uW: { value: [1, 0, 0, 0, 0, 0] }, uGalAt: { value: new THREE.Vector3() }, uFrame: { value: new THREE.Vector4(0, 0, 1, 1) }, uFlow: { value: 0 }, uPulse: { value: 0 }, uMouse: { value: new THREE.Vector2(-9999, -9999) },
    uRing: { value: new THREE.Vector4() }, uPlanAt: { value: new THREE.Vector3() }, uSideAt: { value: new THREE.Vector3() }, uTapeMode: { value: 1 }, uGalMode: { value: 1 },
  };
  const points = new THREE.Points(geo, new THREE.ShaderMaterial({
    uniforms: U, vertexShader: VERT, fragmentShader: FRAG,
    blending: THREE.AdditiveBlending, depthTest: false, depthWrite: false, transparent: true,
  }));
  points.frustumCulled = false;
  const scene = new THREE.Scene(); scene.add(points);
  const cam = new THREE.Camera();

  const rtOpt = { type: THREE.HalfFloatType, depthBuffer: false, minFilter: THREE.LinearFilter, magFilter: THREE.LinearFilter };
  const rtScene = new THREE.WebGLRenderTarget(1, 1, rtOpt);
  const rtA = [new THREE.WebGLRenderTarget(1, 1, rtOpt), new THREE.WebGLRenderTarget(1, 1, rtOpt)];
  const rtB = [new THREE.WebGLRenderTarget(1, 1, rtOpt), new THREE.WebGLRenderTarget(1, 1, rtOpt)];
  const quad = new THREE.Mesh(new THREE.PlaneGeometry(2, 2));
  quad.frustumCulled = false;
  const qScene = new THREE.Scene(); qScene.add(quad);
  const blur = new THREE.ShaderMaterial({ uniforms: { tSrc: { value: null }, uDir: { value: new THREE.Vector2() } }, vertexShader: QUAD_V, fragmentShader: BLUR_F, depthTest: false });
  const final = new THREE.ShaderMaterial({ uniforms: { tScene: { value: rtScene.texture }, tBloomA: { value: rtA[0].texture }, tBloomB: { value: rtB[0].texture } }, vertexShader: QUAD_V, fragmentShader: FINAL_F, depthTest: false });

  let w = 1, h = 1;
  function layout() {
    const dpr = Math.min(devicePixelRatio || 1, 1.75);
    w = contained ? Math.max(1, canvas.clientWidth) : innerWidth; h = contained ? Math.max(1, canvas.clientHeight) : innerHeight;
    renderer.setPixelRatio(dpr); renderer.setSize(w, h, false);
    const W = Math.round(w * dpr), H = Math.round(h * dpr);
    rtScene.setSize(W, H);
    rtA.forEach((r) => r.setSize(Math.max(1, W >> 2), Math.max(1, H >> 2)));
    rtB.forEach((r) => r.setSize(Math.max(1, W >> 3), Math.max(1, H >> 3)));
    // shader works in CSS px, origin bottom-left
    U.uRes.value.set(w, h); U.uDpr.value = dpr;
    const portrait = h > w;
    const rx = contained ? Math.min(w, h) * .38 : portrait ? w * .44 : Math.min(w * .27, h * .385), ry = portrait && !contained ? h * .3 : rx;
    U.uRing.value.set(w / 2, h / 2, rx, ry);
    const m = Math.min(w, h), wide = !contained && w > 900;
    U.uPlanAt.value.set(wide ? w * .34 : w / 2, wide || contained ? h / 2 : h * .66, m * (wide ? .74 : contained ? .8 : .82));
    U.uSideAt.value.set(wide ? w * .68 : w / 2, wide ? h / 2 : h * .68, m * (wide ? .42 : .48));
    // galaxy sits opposite the model copy (copy is on the right on desktop, at the bottom on mobile)
    U.uGalAt.value.set(wide ? w * .3 : w / 2, wide ? h / 2 : h * .7, m * (wide ? .36 : .4));
  }

  // prims: { seg: [x1,y1,x2,y2], w } or { rect: [x,y,w,h], w }; sampled by length (seg) or area * D (rect), scaled by w
  function fill(arr, attr, prims, D = 60) {
    const m = prims.map((p) => (p.seg ? Math.hypot(p.seg[2] - p.seg[0], p.seg[3] - p.seg[1]) : p.rect[2] * p.rect[3] * D) * (p.w ?? 1));
    const total = m.reduce((s, x) => s + x, 0);
    let e = 0, acc = 0;
    for (let n = 0; n < N; n++) {
      const u = ((n + Math.random()) / N) * total;
      while (e < prims.length - 1 && acc + m[e] < u) acc += m[e++];
      const f = m[e] ? (u - acc) / m[e] : 0, p = prims[e], i = byAngle[n];
      if (p.seg) { const [a, b, c, d] = p.seg; arr[i * 2] = a + (c - a) * f; arr[i * 2 + 1] = b + (d - b) * f; }
      else { const [x, y, w, h] = p.rect; arr[i * 2] = x + w * Math.random(); arr[i * 2 + 1] = y + h * Math.random(); }
    }
    attr.needsUpdate = true;
  }
  const setPlanPrims = (prims) => fill(planA, planAttr, prims);
  fill(tapeA, tapeAttr, tapePrims());

  function setPlan(edges) {
    // edges: [[x1,y1,x2,y2], ...] in centred units; sample N points evenly by length
    const len = edges.map(([a, b, c, d]) => Math.hypot(c - a, d - b));
    const total = len.reduce((s, x) => s + x, 0);
    let e = 0, acc = 0;
    for (let n = 0; n < N; n++) {
      const u = ((n + Math.random()) / N) * total;
      while (e < edges.length - 1 && acc + len[e] < u) acc += len[e++];
      const f = len[e] ? (u - acc) / len[e] : 0, [a, b, c, d] = edges[e], i = byAngle[n];
      planA[i * 2] = a + (c - a) * f; planA[i * 2 + 1] = b + (d - b) * f;
    }
    planAttr.needsUpdate = true;
  }

  function pass(mat, src, target) {
    quad.material = mat;
    if (src) mat.uniforms.tSrc.value = src;
    renderer.setRenderTarget(target); renderer.render(qScene, cam);
  }
  function blurInto(rts, from, spread) {
    const [r0, r1] = rts, tx = 1 / r0.width, ty = 1 / r0.height;
    blur.uniforms.uDir.value.set(0, 0); pass(blur, from, r0);
    for (let k = 0; k < 3; k++) {
      blur.uniforms.uDir.value.set(tx * spread, 0); pass(blur, r0.texture, r1);
      blur.uniforms.uDir.value.set(0, ty * spread); pass(blur, r1.texture, r0);
    }
  }
  function render() {
    renderer.setRenderTarget(rtScene); renderer.render(scene, cam);
    blurInto(rtA, rtScene.texture, 1.0);   // tight halo around filaments
    blurInto(rtB, rtA[0].texture, 1.0);    // wide radial glow
    quad.material = final; renderer.setRenderTarget(null); renderer.render(qScene, cam);
  }

  layout();
  return { U, SHAPES, layout, setPlan, setPlanPrims, render, size: () => ({ w, h }) };
}

// a tape measure seen from the side in 3D (oblique projection), as segments; longest side = 1, y up
export function tapePrims() {
  const out = [];
  const P = ([x, y, z]) => [x + z * .55, y + z * .34];
  const seg = (a, b, w = 1) => out.push({ seg: [...P(a), ...P(b)], w });
  const arc = (cx, cy, z, r, a0, a1, w = 1, n = 24) => { for (let i = 0; i < n; i++) { const t0 = a0 + (a1 - a0) * i / n, t1 = a0 + (a1 - a0) * (i + 1) / n; seg([cx + Math.cos(t0) * r, cy + Math.sin(t0) * r, z], [cx + Math.cos(t1) * r, cy + Math.sin(t1) * r, z], w); } };
  const H = Math.PI / 2, R = .2, Z = .44, h = .5;
  // case: rounded front face
  const face = (z, parts, w) => {
    if (parts.top) seg([-h + R, h, z], [h - R, h, z], w);
    if (parts.right) seg([h, h - R, z], [h, -h + R, z], w);
    if (parts.bottom) seg([h - R, -h, z], [-h + R, -h, z], w);
    if (parts.left) seg([-h, -h + R, z], [-h, h - R, z], w);
    if (parts.tr) arc(h - R, h - R, z, R, 0, H, w);
    if (parts.tl) arc(-h + R, h - R, z, R, H, 2 * H, w);
    if (parts.bl) arc(-h + R, -h + R, z, R, 2 * H, 3 * H, w);
    if (parts.br) arc(h - R, -h + R, z, R, 3 * H, 4 * H, w);
  };
  const all = { top: 1, right: 1, bottom: 1, left: 1, tr: 1, tl: 1, bl: 1, br: 1 };
  face(0, all, 2.2);
  face(Z, { top: 1, right: 1, tr: 1 }, 1.4);
  arc(-h + R, h - R, Z, R, H, H * 1.5, 1.4, 10);
  arc(h - R, -h + R, Z, R, -H * .5, 0, 1.4, 10);
  const ct = (a) => [Math.cos(a) * R, Math.sin(a) * R];
  for (const [cx, cy, a] of [[-h + R, h - R, H * 1.5], [h - R, -h + R, -H * .5]]) { const [dx, dy] = ct(a); seg([cx + dx, cy + dy, 0], [cx + dx, cy + dy, Z], 1.4); }
  // hub and the rivet in the middle of the face
  arc(-.04, .04, 0, .27, 0, 4 * H, 1.3, 48);
  arc(-.04, .04, 0, .07, 0, 4 * H, 1.6, 20);
  // lock button on top
  seg([.06, h, .12], [.06, h + .07, .12], 1.2); seg([.06, h + .07, .12], [.3, h + .07, .12], 1.2); seg([.3, h + .07, .12], [.3, h, .12], 1.2);
  seg([.06, h + .07, .12], [.06, h + .07, .3], .8); seg([.3, h + .07, .12], [.3, h + .07, .3], .8);
  // the tape: a slightly cupped strip coming out of the case
  const L = 2.5, y0 = -.42, z0 = .05, z1 = .39, x0 = h;
  const cup = (z) => y0 + .035 * Math.sin(Math.PI * (z - z0) / (z1 - z0));
  seg([x0, y0, z0], [x0 + L, y0, z0], 2); seg([x0, y0, z1], [x0 + L, y0, z1], 1.6);
  for (let i = 0; i < 6; i++) { const za = z0 + (z1 - z0) * i / 6, zb = z0 + (z1 - z0) * (i + 1) / 6; seg([x0 + L, cup(za), za], [x0 + L, cup(zb), zb], 1.4); }
  // ticks: millimetre-ish marks, longer every 5 and 10
  for (let i = 1; i * .05 < L - .04; i++) { const x = x0 + i * .05, k = i % 10 === 0 ? .2 : i % 5 === 0 ? .13 : .07; seg([x, cup(z0 + k / 2), z0], [x, cup(z0 + k / 2), z0 + k], i % 10 === 0 ? .9 : .5); }
  // end hook: small plate hanging down
  seg([x0 + L, y0, z0], [x0 + L, y0 - .12, z0], 1.4); seg([x0 + L, y0 - .12, z0], [x0 + L, y0 - .12, z1], 1.4); seg([x0 + L, y0 - .12, z1], [x0 + L, y0, z1], 1.2);
  // centre and scale
  let a = Infinity, b = Infinity, c = -Infinity, d = -Infinity;
  for (const { seg: [x1, y1, x2, y2] } of out) { a = Math.min(a, x1, x2); c = Math.max(c, x1, x2); b = Math.min(b, y1, y2); d = Math.max(d, y1, y2); }
  const k = 1 / Math.max(c - a, d - b), mx = (a + c) / 2, my = (b + d) / 2;
  for (const p of out) p.seg = [(p.seg[0] - mx) * k, (p.seg[1] - my) * k, (p.seg[2] - mx) * k, (p.seg[3] - my) * k];
  return out;
}

// floor plan as prims. mode: outline | walls (thick walls with door gaps) | filled (solid furniture) | both
export function planPrims(room, pieces, mode = "outline") {
  const W = room.width, D = room.depth, k = 1 / Math.max(W, D), out = [];
  const P = (x, y) => [(x - W / 2) * k, (D / 2 - y) * k];
  const seg = (x1, y1, x2, y2, w = 1) => out.push({ seg: [...P(x1, y1), ...P(x2, y2)], w });
  const rect = (x, y, w, d, wt) => { const [a, b] = P(x, y + d); out.push({ rect: [a, b, w * k, d * k], w: wt }); };
  const outline = (x, y, w, d, wt = 1) => { seg(x, y, x + w, y, wt); seg(x + w, y, x + w, y + d, wt); seg(x + w, y + d, x, y + d, wt); seg(x, y + d, x, y, wt); };
  const thick = mode === "walls" || mode === "both", solid = mode === "filled" || mode === "both";
  if (thick) {
    const T = 12;
    // each wall as intervals along its length, minus doors; windows become two thin lines
    const walls = { north: [-T, -T, W + 2 * T, "h"], south: [-T, D, W + 2 * T, "h"], west: [-T, 0, D, "v"], east: [W, 0, D, "v"] };
    for (const [name, [x, y, len, o]] of Object.entries(walls)) {
      const cuts = room.openings.filter((q) => q.wall === name).map((q) => [q.offset + (o === "h" ? T : 0), q.offset + q.width + (o === "h" ? T : 0), q.type]).sort((p, q) => p[0] - q[0]);
      let at = 0;
      for (const [s, e, type] of [...cuts, [len, len, null]]) {
        if (s > at) o === "h" ? rect(x + at, y, s - at, T, 2.4) : rect(x, y + at, T, s - at, 2.4);
        if (type === "window") for (const f of [.25, .75]) o === "h" ? seg(x + s, y + T * f, x + e, y + T * f, 1.2) : seg(x + T * f, y + s, x + T * f, y + e, 1.2);
        at = Math.max(at, e);
      }
    }
  } else { outline(0, 0, W, D, 2); }
  for (const [, , , , x, y, w, d] of pieces) {
    if (solid) { rect(x, y, w, d, .45); outline(x, y, w, d, .7); } else outline(x, y, w, d);
  }
  return out;
}
