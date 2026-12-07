import numpy as np, wave
SR=48000; BPM=120; B=60/BPM; DUR=21.0; N=int(SR*DUR)
L=np.zeros(N); R=np.zeros(N)
def f(m): return 440*2**((m-69)/12)
def add(sig,t,g=1.0,pan=0.0):
    i=int(t*SR); s=sig[:max(0,N-i)]
    L[i:i+len(s)]+=s*g*(1-pan)**.5; R[i:i+len(s)]+=s*g*(1+pan)**.5
def env(n,a,d): t=np.arange(n)/SR; return np.minimum(1,t/a)*np.exp(-t/d)
def kick():
    n=int(.35*SR); t=np.arange(n)/SR; fr=45+90*np.exp(-t*30)
    return np.sin(2*np.pi*np.cumsum(fr)/SR)*env(n,.002,.12)
def hat():
    n=int(.06*SR); x=np.random.randn(n); x=np.diff(x,prepend=0); return x*env(n,.001,.015)*.5
def clap():
    n=int(.2*SR); x=np.random.randn(n); x=np.convolve(x,np.ones(8)/8,'same'); return x*env(n,.002,.05)
def saw(fr,n):
    t=np.arange(n)/SR; return sum(np.sin(2*np.pi*fr*k*t)/k for k in range(1,9))
def pad(notes,dur):
    n=int(dur*SR); t=np.arange(n)/SR
    s=sum(np.sin(2*np.pi*f(m)*t)+.4*np.sin(2*np.pi*f(m)*1.003*t)+.2*np.sin(2*np.pi*f(m+12)*t) for m in notes)
    e=np.minimum(1,t/.3)*np.minimum(1,(dur-t)/.3); return s*e/len(notes)
def pluck(m,dur=.4):
    n=int(dur*SR); t=np.arange(n)/SR
    return (np.sin(2*np.pi*f(m)*t)+.3*np.sin(2*np.pi*f(m)*2*t))*env(n,.003,.12)
def bass(m,dur):
    n=int(dur*SR); s=saw(f(m),n); s=np.convolve(s,np.ones(24)/24,'same'); return s*env(n,.005,dur*.8)
# A minor: Am F C G, one chord per bar (2s)
prog=[[57,60,64],[53,57,60],[48,52,55],[55,59,62]]
roots=[45,41,36,43]
bars=int(DUR/2)+1
for b in range(bars):
    t0=b*2; ch=prog[b%4]
    if t0<DUR: add(pad(ch,2.0),t0,.10)
    for k in range(4):
        tb=t0+k*B
        if tb>=DUR-0.01: continue
        intro = tb<3.0
        if not intro and tb<18.0: add(kick(),tb,.55)
        if tb>=18.0 and k==0: add(kick(),tb,.4)
        if not intro and tb<18: add(hat(),tb+B/2,.18,.3)
        if not intro and k in (1,3) and tb<18: add(clap(),tb,.13,-.1)
        if not intro and tb<18: add(bass(roots[b%4],B*.9),tb+B/2,.16)
    # melody: arpeggio of chord, 8ths, from scene 3 on
    if 7<=t0<18:
        seq=[ch[0]+12,ch[1]+12,ch[2]+12,ch[1]+12]
        for k in range(8): add(pluck(seq[k%4]),t0+k*B/2,.07,.25 if k%2 else -.25)
# hook: soft pluck hits on line reveals
add(pluck(76,1.2),0.1,.10); add(pluck(72,1.2),0.9,.10)
# typing ticks (in key: high A, quiet) at 4.0,4.18,4.36
for tt in (4.0,4.18,4.36): add(pluck(93,.08),tt,.03)
# click on Plan button (6.0) + riser before cut to result
add(pluck(81,.3),6.0,.08)
n=int(1.0*SR); t=np.arange(n)/SR; x=np.random.randn(n); x=np.convolve(x,np.ones(30)/30,'same')
add(x*(t/1.0)**2*.5,6.0,.25)
# soft whooshes on cuts
for c in (3,11,15,18):
    n=int(.5*SR); t=np.arange(n)/SR; x=np.convolve(np.random.randn(n),np.ones(60)/60,'same')
    add(x*np.sin(np.pi*t/.5)**2,c-.25,.35)
# budget count chimes, outro chord
add(pluck(69,1.5),16.0,.09); add(pluck(76,1.5),16.0,.07)
add(pad([57,64,69,72],3.0),18.0,.12)
# simple reverb: few feedback taps
def verb(x):
    y=x.copy()
    for d,g in ((0.031,.3),(0.047,.25),(0.071,.2),(0.113,.15),(0.173,.1)):
        i=int(d*SR); y[i:]+=x[:-i]*g
    return y
L,R=verb(L),verb(R[::1])
m=max(abs(L).max(),abs(R).max()); L=np.tanh(L/m*1.2)*.8; R=np.tanh(R/m*1.2)*.8
fade=np.ones(N); fn=int(.8*SR); fade[-fn:]=np.linspace(1,0,fn); L*=fade; R*=fade
out=(np.stack([L,R],1)*32767).astype(np.int16)
w=wave.open("music.wav","wb"); w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR); w.writeframes(out.tobytes()); w.close()
