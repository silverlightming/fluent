"""Optional rebuild of the dimensionless F005 tool field grid (requires NumPy).
Print the CSV to stdout. Uses no trajectories. SI voltage is not required.

Two parallel plates at z=0 (tool), z=1 (work) have potentials 0, 1.
One neutral conducting sphere at c, radius a in units of the gap.
Each axial multipole l>=1 is (a/R)**(l+1) P_l(cos(theta)).
Omitting l=0 enforces zero total charge. Image centers 2k+c and
2k-c have relative coefficients 1 and (-1)**(l+1), respectively.
Solve for a floating equipotential at K+1 Gauss nodes and evaluate
the normal derivative at the point on the tool facing the center.
"""
from functools import lru_cache
import numpy as np
from numpy.polynomial.legendre import leggauss

def basis(r,z,a,c,K,M,dz=False):
    # Basis l=1..K; zero monopole enforces neutrality. Reflections at both plates.
    k=np.arange(-M,M+1,dtype=float)
    p=np.concatenate([2*k+c,2*k-c])
    dx=z[:,None]-p[None,:]
    R=np.hypot(r[:,None],dx)
    u=dx/R; t=a/R
    tm=t.copy();prev=np.ones_like(u);now=u.copy()
    terms=[]
    for l in range(1,K+1):
        nxt=((2*l+1)*u*now-l*prev)/(l+1)
        tm=tm*t
        q=-(l+1)/a*(tm*t)*nxt if dz else tm*now
        terms.append(q[:,:len(k)].sum(axis=1)+(-1)**(l+1)*q[:,len(k):].sum(axis=1))
        prev,now=now,nxt
    return np.stack(terms,axis=1)
@lru_cache(None)
def nodes(K):
    return leggauss(K+1)[0]
def solve(H,d,b,K=24,M=50,full=False):
    a=d/(2*H); c=(b+d/2)/H;assert c>a and c<1-a
    # Surface equipotential, background dimensionless potential z.
    u=nodes(K);z=c+a*u;r=a*np.sqrt(1-u**2)
    B=basis(r,z,a,c,K,M)
    x=np.linalg.solve(np.column_stack((B,-np.ones(len(z)))),-z)
    q=x[:-1];Vs=x[-1]
    e=1+basis(np.zeros(2),np.array([0.,1.]),a,c,K,M,True)@q
    result={'tool':float(abs(e[0])),'work':float(abs(e[1])),'Vs':float(Vs)}
    if full:
        u=np.linspace(-1,1,153)
        r=a*np.sqrt(1-u**2);z=c+a*u
        result['sphere_resid']=float(np.max(abs(z+basis(r,z,a,c,K,M)@q-Vs)))
        rr=np.linspace(0,1.6,81)
        result['wall_resid']=float(max(np.max(abs(basis(rr,np.full_like(rr,Z),a,c,K,M)@q)) for Z in [0,1]))
        result['max_offaxis_minus_axis']=float(np.max(abs(1+basis(rr,0*rr,a,c,K,M,True)@q))-abs(e[0]))
    return result


def main():
    clearances = [j/4 for j in range(20,40)] + [j/2 for j in range(20,40)] + list(range(20,76))
    print('gap_um,' + ','.join(f'{x:g}' for x in clearances))
    for gap in range(150,301,5):
        ratios = [solve(gap,50.,x,K=24,M=42)['tool'] for x in clearances]
        print(str(gap) + ',' + ','.join(f'{k:.10f}' for k in ratios))


if __name__ == '__main__':
    main()
