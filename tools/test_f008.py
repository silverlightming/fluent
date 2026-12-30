"""Offline physics and bookkeeping checks for the F008 screen."""
import math
import unittest

if __package__:
    from . import f008 as f
else:
    import f008 as f


class Screen(unittest.TestCase):
    def test_two_by_two(self):
        x = f.split(5, 8, 6, 11)
        self.assertEqual(x["particle"], 4)
        self.assertEqual(x["water"], 2)
        self.assertEqual(x["interaction"], 2)
        self.assertEqual(x["total"], x["particle"]+x["water"])
        with self.assertRaises(ValueError):
            f.split(1, 2, float("nan"), 4)

    def test_archive(self):
        a = f.archive()
        self.assertAlmostEqual(a["net_exit","5"]["particle"], .668121949425)
        self.assertAlmostEqual(a["net_exit","5"]["total"], .436989888322)
        self.assertLess(a["residence_end","5"]["particle"], 0)

    def test_no_gravity(self):
        v,h,lead,shift,area = f.transit(100, gravity=0.)
        self.assertAlmostEqual(v, f.LENGTH/f.U, places=9)
        self.assertEqual((v-h,lead,shift,area),(0.,0.,0.,0.))

    def test_stokes_solution(self):
        for d in (25, 50, 100, 150):
            tau, a, _ = f.coefficients(d)
            for t in (.55, 6.3, 40.):
                expected = tau*a*(t + tau*math.expm1(-t/tau))
                y = f.motion(d, "H", duration=t, stokes=True)[2]
                self.assertAlmostEqual(y, expected, delta=2e-9)

    def test_rotation_and_terminal(self):
        for d in (25, 50, 100, 150):
            tau, a, re = f.coefficients(d)
            u = f.terminal(d)
            self.assertAlmostEqual(a*tau, u*(1+.15*(re*u)**.687), places=12)
            _,z,_ = f.motion(d, "V", duration=40.)
            _,h,y = f.motion(d, "H", duration=40.)
            self.assertAlmostEqual(h-z, y, places=9)
            self.assertTrue(0 < y < u*40.)

    def test_geometry(self):
        for d in (25,100,150):
            expected = math.pi*((f.OUTER-d/2000)**2-(f.INNER+d/2000)**2)
            actual = sum(dx*sum(lanes) for dx,lanes in f._lanes(d,4096))
            self.assertAlmostEqual(actual/expected, 1., delta=5e-6)
            self.assertEqual(f.intercepted_pct(d, 0.), 0.)
            self.assertAlmostEqual(f.intercepted_pct(d, 16.), 100.)
            self.assertLess(f.intercepted_pct(d,.1),f.intercepted_pct(d,.4))

    def test_step_grid_refinement(self):
        v,h,lead,shift,area = f.transit(100)
        fine = f.transit(100,n=8192,step=.01)
        self.assertLess(abs(lead-fine[2]),1e-6)
        self.assertLess(abs(shift-fine[3]),1e-4)
        self.assertLess(abs(area-fine[4]),.001)
        self.assertAlmostEqual(f.motion(100,"H",length=f.LENGTH,speed=f.U*h/v)[0],v,places=9)

    def test_validation(self):
        for kw in (dict(duration=0),dict(length=0),dict(duration=1,step=0),
                   dict(duration=1,mu=0),dict(length=1,speed=0),dict(length=1,duration=1)):
            with self.assertRaises(ValueError):
                f.motion(50, "V", **kw)


if __name__ == "__main__":
    unittest.main()
