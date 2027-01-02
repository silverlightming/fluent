"""根据李东等《大面积钛合金电火花加工放电产物运动规律研究》图7和式（7）
生成等密度实心球假设下的细屑质量参考分布。DOI 10.3901/JME.2017.21.200。
原文为紫铜电极、煤油、钛合金单脉冲电火花。未确认原文材料牌号为 TC4。
这是跨工艺对照，不代表铜包石墨电极水气电弧铣削的实测源谱。
直径以 μm 为单位参与积分。10–100 μm 范围和组界由本项目选定。
纯 Python 3，无需第三方依赖。默认向标准输出写出含表头的两列文本。
python TC4_Li2017_weights.py
python TC4_Li2017_weights.py --audit
"""
from math import exp, fsum
import sys
EDGES = (10,30,35,40,45,50,55,100)
def f(d):
    return 0.1351*exp(-((d-35.32)/5.953)**2)+0.1776*exp(-((d-41.41)/11.06)**2)

def moment(a,b,k,n=2048):
    # 复合 Simpson 法
    if n<2 or n%2: raise ValueError("n should be a positive even integer")
    h=(b-a)/n
    def val(i):
        x=a+i*h
        return f(x)*x**k
    return (val(0)+val(n)+fsum((4 if i%2 else 2)*val(i) for i in range(1,n)))*h/3

def bins(edges=EDGES,n=2048):
    if len(edges)<2 or edges[0]<=0 or any(a>=b for a,b in zip(edges,edges[1:])):
        raise ValueError("need positive, increasing edges")
    rows=[(a,b,moment(a,b,0,n),moment(a,b,3,n)) for a,b in zip(edges,edges[1:])]
    N=fsum(t[2] for t in rows)
    M=fsum(t[3] for t in rows)
    return [(a,b,(m/q)**(1/3),q/N,m/M) for a,b,q,m in rows]

def quantile(p,k,edges=EDGES):
    low,high=edges[0],edges[-1]
    target=p*moment(low,high,k,8192)
    for _ in range(55):
        mid=(low+high)/2
        if moment(edges[0],mid,k,4096)<target: low=mid
        else: high=mid
    return (low+high)/2

def make_txt(rows):
    return "Li2017_EDM_reference\ndiameter_m mass_fraction\n"+''.join(
        f"{d*1e-6:.14e} {w:.14f}\n" for a,b,d,x,w in rows)

def verify(rows):
    fine=bins(n=4096)
    assert max(abs(x-y) for a,b in zip(rows,fine) for x,y in zip(a,b)) < 1e-8
    assert all(a<d<b and min(x,w)>0 for a,b,d,x,w in rows)
    assert all(abs(fsum(t[k] for t in rows)-1)<1e-12 for k in (3,4))
    m3=fsum(x*d**3 for a,b,d,x,w in rows)
    assert max(abs(w-x*d**3/m3) for a,b,d,x,w in rows)<1e-12

if __name__=='__main__':
    rows=bins()
    verify(rows)
    if '--audit' in sys.argv:
        print('lower_um upper_um representative_um number_fraction mass_fraction')
        for r in rows: print(' '.join(f'{v:.10f}' for v in r))
        for k,label in [(0,'number'),(3,'mass')]:
            print(label,'D10 D50 D90 (um)',*[round(quantile(p,k),5) for p in (.1,.5,.9)])
    else:
        sys.stdout.write(make_txt(rows))
