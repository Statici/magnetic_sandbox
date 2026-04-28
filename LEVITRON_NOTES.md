# Levitron Research Notes

## Purpose

These notes collect literature and design inferences for Levitron-like hovering
tops, with an emphasis on one question:

What magnetic field geometry gives the widest trapped 3D motion and the widest
useful spin window for a permanent-magnet top with known mass, inertia, and
magnetic moment?

Short answer:

The classic vertical Levitron field is not close to ideal if the goal is a wide
and forgiving trap. The literature points to a much better target: a composite
static field whose magnitude `|B|` forms a broad, nonzero-bias 3D bowl, with
gravity shifting the equilibrium slightly down the bowl, and with the local
curvatures of `|B|` made as gentle and independently tunable as possible.
Michaelis-style "macro-trap + micro-trap" geometries are much closer to this
ideal than a single repulsive base magnet alone.

## Main Sources

- M. V. Berry, "The Levitron: an adiabatic trap for spins," Proc. R. Soc. A 452
  (1996), DOI: https://doi.org/10.1098/rspa.1996.0062
  Metadata and abstract: https://research-information.bris.ac.uk/en/publications/the-levitronsuptsupsupmsup-an-adiabatic-trap-for-spins/
- M. D. Simon, L. O. Heflinger, S. L. Ridgway, "Spin stabilized magnetic levitation,"
  Am. J. Phys. 65 (1997), DOI: https://doi.org/10.1119/1.18488
  Public summary and tutorial pages: https://www.physics.ucla.edu/marty/levitron/
- T. B. Jones, M. Washizu, R. Gans, "Simple theory for the Levitron,"
  J. Appl. Phys. 82 (1997), DOI: https://doi.org/10.1063/1.365856
  Metadata: https://cir.nii.ac.jp/crid/1360011144699789952
- R. F. Gans, T. B. Jones, M. Washizu, "Dynamics of the Levitron,"
  J. Phys. D: Appl. Phys. 31 (1998), DOI: https://doi.org/10.1088/0022-3727/31/6/015
  Public PDF: https://dydaktyka.fizyka.umk.pl/Pliki/Dynamics_of_the_Levitron.pdf
- H. R. Dullin, R. W. Easton, "Stability of Levitrons,"
  Physica D 126 (1999), DOI: https://doi.org/10.1016/S0167-2789(98)00251-6
  Abstract: https://www.sciencedirect.com/science/article/abs/pii/S0167278998002516
- S. Gov, S. Shtrikman, H. Thomas, "On the dynamical stability of the hovering magnetic top,"
  Physica D 126 (1999), DOI: https://doi.org/10.1016/S0167-2789(98)00282-6
  Abstract: https://www.sciencedirect.com/science/article/abs/pii/S0167278998002826
- P. Flanders, S. Gov, S. Shtrikman, H. Thomas, "On the spinning motion of the hovering magnetic top,"
  Physica D 126 (1999), DOI: https://doi.org/10.1016/S0167-2789(98)00283-8
  Metadata and abstract: https://weizmann.elsevierpure.com/en/publications/on-the-spinning-motion-of-the-hovering-magnetic-top/
- S. Gov, S. Shtrikman, "How High Can the U-CAS Fly?" arXiv:physics/9902002
  PDF mirror: https://citeseerx.ist.psu.edu/document?doi=bb07a3fe7325dfe05c2b6359edb042b6023223cd&repid=rep1&type=pdf
- M. Michaelis, B. Bingham, M. Charlton, C. A. Isaac, "A variety of Levitrons: a review,"
  Eur. J. Phys. 42 (2021), DOI: https://doi.org/10.1088/1361-6404/abbc2c
  Open PDF: https://strathprints.strath.ac.uk/74954/1/Michaelis_etal_EJP_2020_A_variety_of_Levitrons.pdf
- C. M. Giordano, A. Olvera, "Asymptotic study of the Levitron dynamics,"
  Eur. Phys. J. Spec. Top. 231 (2022), DOI: https://doi.org/10.1140/epjs/s11734-021-00418-0
  Open PDF mirror: https://ri.conicet.gov.ar/bitstream/handle/11336/210886/CONICET_Digital_Nro.7f121b75-72f4-42e9-ac63-1088a3c197f9_S.pdf?isAllowed=y&sequence=5
- A. Erbing, "The Levitron," master's thesis, useful derivation summary and
  axisymmetric field expansion:
  https://3dhouse.se/ingemar/exjobb/AxelErbing.pdf

## Literature Notes

### Berry 1996

- Berry gives the key conceptual move: the top is not stable because a fixed
  dipole sits in a static field. It is stable because the rapidly spinning dipole
  adiabatically follows the local field direction, so the relevant energy is
  effectively `U = mg z + mu |B|` for the repulsive orientation.
- This converts the problem into a low-field-seeking trap problem, analogous to
  magnetic traps for neutral particles.
- Berry also emphasizes how shallow the classic trap is. This is already a hint
  that the raw Levitron field is physically workable but not geometrically kind.

### Simon, Heflinger, Ridgway 1997

- They make the practical stability story very clear:
  levitation fails if the top spins too slowly, but it also fails if it spins too
  fast.
- The upper spin limit comes from precession slowing down as spin rises. If the
  top cannot reorient to the changing local field during lateral motion, radial
  confinement is lost and Earnshaw-like behavior returns.
- Their public tutorial also states that the levitation height for a ring base is
  just above the inflection point of the on-axis field profile, not at some large,
  generous minimum.

### Jones, Washizu, Gans 1997

- Their simplified axisymmetric dipole model is very useful for design thinking.
- They show that a top with fixed axis cannot be radially stable at the hover
  point, but a top that stays approximately aligned with the local field can be.
- Measured on-axis fields are enough to predict stable hover intervals fairly
  well, which means local field derivatives are the right language for a design
  target.

### Gans, Jones, Washizu 1998

- Full coupled dynamics confirm that there is a real region of persistent
  levitation, but also several distinct failure modes:
  too little spin, too much initial tilt, and too much spin.
- This matters for field design because "more stiffness everywhere" is not always
  better. Very stiff curvature can push translational motion into a regime where
  the top cannot adiabatically track the field texture.

### Dullin, Easton 1999

- This is the strongest warning against treating the Levitron as a one-number
  gyroscope problem.
- They analyze the exact 6-DOF stability problem and show that stable operation
  exists only within finite spin intervals, with instability appearing at both
  low and high spin through Hamiltonian bifurcations.
- Their work supports the idea that the "best field" is the field that creates
  the largest stable interval in a multidimensional parameter space, not simply
  the strongest restoring force.

### Gov, Shtrikman, Thomas 1999

- Their linear stability work again ties stable hovering to the coexistence of
  constraints on height, mass, and spin.
- The Levitron should be thought of as a trap-design problem, not just a balance
  problem.

### Flanders, Gov, Shtrikman, Thomas 1999

- They observe synchronous motion and show that small mismatch between magnetic
  moment axis and symmetry axis changes the effective lower spin threshold.
- This is a reminder that a field geometry should tolerate small body imperfections.
- A broad macro-trap helps here because it gives the system more room before
  those imperfections couple into escape.

### Gov and Shtrikman 1999, maximum height bounds

- They derive bounds on how high a Levitron-like top can hover for a given
  magnetization and `mu/(m g)`.
- The important design lesson is that the support problem is fundamentally set by
  the top's magnetic moment-to-weight ratio.
- Any field-shape optimization still has to respect the simple scaling
  `support gradient ~ m g / mu`.

### Michaelis et al. 2021 review

- This paper is extremely relevant to the present question because it is about
  making Levitrons less delicate.
- Their key idea is superposition of a standard Berry/SHR micro-trap with a much
  broader macro-trap.
- They report much larger effective stable volumes for horizontal-axis variants
  and easier operation than classic vertical-axis Levitrons.
- The conceptual lesson is stronger than the specific hardware:
  if you want a forgiving device, do not rely on the classic shallow repulsive
  base alone. Add a second trapping structure that shapes `|B|` on a larger scale.

### Giordano and Olvera 2022

- Their asymptotic and Hamiltonian analysis highlights nonlinear mode coupling,
  invariant regions, and persistent-levitation islands in phase space.
- This supports treating "capture volume in phase space" as the real optimization
  target, not just linearized stiffness near one equilibrium point.

### Erbing thesis

- This thesis gives a clean axisymmetric expansion of the field magnitude near the
  axis and turns the literature into design inequalities.
- For an axisymmetric base with scalar potential derivatives `phi1, phi2, phi3`
  along the axis, the classic stability conditions reduce to:
  `phi1` and `phi2` opposite sign for equilibrium,
  `phi1` and `phi3` same sign for vertical stability,
  and `phi2^2 - 2 phi3 phi1 > 0` for horizontal stability.
- This is the practical local form of the classic Levitron trade-off.

## Core Physics Summary

For a spinning top in the adiabatic regime, the effective energy is

`U_eff(r) = m g z + mu |B(r)|`

for the repulsive, low-field-seeking orientation.

At the hover point `r = r*`, force balance requires

`d|B|/dz = -m g / mu`

with `z` taken upward.

This already tells us something important:

- the support gradient is fixed once `m` and `mu` are fixed,
- so the design freedom is mostly in the local bias field `B* = |B(r*)|`,
- the second derivatives of `|B|`,
- and the higher-order shape of the surrounding basin.

## Local Field Expansion That Matters

Near a chosen hover point, the useful field-magnitude model is

`|B| ~= B* + G z + 1/2 (k_x x^2 + k_y y^2 + k_z z^2) + higher-order terms`

with `G = -m g / mu` at equilibrium after gravity is included.

Then the small-motion translational frequencies are

`omega_x = sqrt(mu k_x / m)`

`omega_y = sqrt(mu k_y / m)`

`omega_z = sqrt(mu k_z / m)`

The precession rate about the local field is approximately

`omega_p ~= mu B* / L ~= mu B* / (I_3 Omega_spin)`

with `I_3` the spin-axis inertia and `Omega_spin` the body spin.

This gives the central trade-off:

- If `B*` is too small, the field direction changes too much over the occupied
  region and adiabatic following becomes fragile.
- If `B*` is too large, the lower spin threshold rises.
- If `k_x, k_y, k_z` are too large, orbital motion is too fast and the upper spin
  threshold drops.
- If `k_x, k_y, k_z` are too small, the trap is broad but weak and outer-wall
  escape becomes easy.

So the best field is not "maximum curvature." It is "minimum curvature consistent
with adequate trap depth."

That is the first big design conclusion.

## Classical Vertical Levitron Limitation

For the conventional axisymmetric vertical base, the local curvatures are not
independent.

Using the standard on-axis expansion of the field magnitude for an axisymmetric
source, one gets

`|B|(r, z*) ~= B0 + B0' dz + 1/2 B0'' dz^2 + r^2 (B0'^2 / (8 B0) - B0'' / 4)`

evaluated at the hover height `z*`.

This implies:

- vertical stability requires `B0'' > 0`,
- radial stability requires `B0'^2 > 2 B0 B0''`.

Equivalently, in stiffness language, the axisymmetric base forces a trade-off of
the form

`k_r = B0'^2 / (4 B0) - k_z / 2`

up to the usual local-identification conventions.

In plain English:

- for a classic vertical Levitron, making the vertical well stiffer softens the
  radial well,
- making the radial well stiffer pushes you toward the edge of vertical
  admissibility,
- and both are tied to the support gradient that is already fixed by `m g / mu`.

This is why the classical Levitron is so delicate.

## What The "Ideal" Field Shape Looks Like

### For one specific top

If the top geometry, mass, and moment are fixed, the ideal field is:

1. A nonzero-bias magnetic-magnitude bowl.
2. The bowl minimum lies slightly above the actual hover point, so gravity pulls
   the top down the bowl until the local slope balances `m g / mu`.
3. The quadratic core of the bowl is gentle, so translational frequencies stay
   well below the precession rate across the full desired spin range.
4. The outer bowl walls steepen noticeably away from the hover point, so the top
   gets a large spatial range before reaching the escape boundary.
5. The field direction rotates smoothly across the occupied region. Sudden
   directional twist is bad even if `|B|` itself looks favorable.

In compact form, the target is not a narrow paraboloid. It is a flat-bottom,
steep-wall, nonzero-bias `|B|` well.

### For a family of tops

If one field should accommodate many tops, the ideal field is not one exact shape.
It is a tunable field family with independently adjustable local descriptors:

- `B*` sets precession scale and upper-spin friendliness.
- `G` sets weight support through `m g / mu`.
- `k_x, k_y` set lateral confinement.
- `k_z` sets vertical confinement.
- higher-order wall terms set trap depth and capture volume.

The magnet assembly should therefore expose these as separate knobs as much as
possible instead of letting one base magnet set all of them at once.

## Best Geometry Family From The Literature

The literature points toward a gravity-biased magnetic-minimum trap, not toward a
single repulsive base magnet.

The most promising field family is a permanent-magnet analogue of an
Ioffe-Pritchard-like trap:

- a finite nonzero field magnitude at the trap center or just above the hover point,
- one structure that supplies the vertical support gradient,
- another structure that creates broad lateral restoring curvature,
- and optional mirror or puller structures that deepen the outer well without
  over-tightening the central core.

This is very close in spirit to the Michaelis "macro-trap + micro-trap" idea.
The Ioffe-Pritchard comparison is my own inference from Berry's neutral-trap
analogy, the axisymmetric trade-offs above, and the much larger stable volumes
reported for macro-trap geometries.

Practical implications:

- A single ring or dish base can hover a top, but it is not the right answer if
  your objective is maximum usable phase-space volume.
- A composite array of static magnets is better:
  one subset for support, one for bias, one for lateral shaping, one for outer-wall depth.
- The broad macro-trap should do as much translational confinement as possible.
  The classical Berry micro-trap should then only need to keep the spinning dipole
  adiabatically aligned and suppress Earnshaw escape locally.

## Design Rules Inferred From The Research

These are my current best inferences from the papers above plus the local
stability equations.

### Rule 1: Moderate nonzero bias beats near-zero bias

Reason:

- larger `B*` slows the change in field direction across the occupied region and
  raises the precession rate for a given angular momentum,
- but overly large `B*` raises the lower spin threshold.

So the sweet spot is not "as much field as possible." It is "enough bias to make
the direction texture gentle, but not so much that low-spin trapping disappears."

### Rule 2: Gentle central curvature is better than aggressive stiffness

Reason:

- translational frequencies scale like `sqrt(mu k_i / m)`,
- upper-spin stability worsens when orbital motion approaches the precession rate.

So widening the spin window and widening the 3D motion range both favor small
central `k_i`.

### Rule 3: Steep outer walls are still desirable

Reason:

- small `k_i` alone makes a soft trap with poor depth,
- but wide motion requires a large basin before escape.

This is why the ideal well is flat-bottomed and steep-walled, not uniformly weak.

### Rule 4: Decouple vertical support from lateral confinement

Reason:

- the classical axisymmetric Levitron ties these together through Maxwell
  constraints on the on-axis field.
- a composite trap lets you keep the required vertical gradient without having to
  pay for it with fragile lateral confinement.

### Rule 5: Preserve smooth field-direction texture

Reason:

- the top follows the direction of `B`, not only the magnitude.
- abrupt directional swing over the orbit increases nonadiabaticity and shrinks
  the upper spin limit.

A strong bias component and a broad trap geometry both help.

### Rule 6: Avoid low-order frequency resonances when possible

Reason:

- nonlinear studies show mode coupling and persistent/escaping islands in phase space.
- very simple ratios among bounce, precession, and nutation frequencies are likely
  to be bad neighborhoods.

This suggests keeping translational frequencies well separated from the main
precession and nutation scales.

### Rule 7: Robust traps should tolerate imperfect tops

Reason:

- real tops have slight misalignment between mechanical and magnetic axes,
  temperature-dependent magnetization, launch tilt, and air disturbances.
- the classic vertical Levitron is notoriously sensitive to exactly these effects.

This again favors a macro-trap with larger physical and phase-space extent.

## Best Working Hypothesis

If the goal is "widest trapped 3D motion and widest useful spin range," my best
current hypothesis is this:

The ideal field is a broad 3D low-field-seeking `|B|` well with a finite bias
field at its minimum, with gravity offsetting the equilibrium below that minimum,
and with the central harmonic stiffness kept intentionally weak while the outer
trap walls are strengthened by additional magnets.

That is much closer to a permanent-magnet version of a neutral-particle magnetic
minimum trap than to a classic single-base Levitron.

## What This Means For Magnet Arrays

A good static-magnet architecture for search and optimization should probably have
at least four functional groups:

1. A support group below the top that sets the required upward gradient.
2. A bias group that sets a finite `B*` and smooths field-direction changes.
3. A lateral-shaping group, likely arranged in a quadrupole, V, or outrigger-like
   pattern, that broadens the radial well without sharply increasing center stiffness.
4. An outer-wall group, possibly above or around the trap, that adds depth at
   larger excursion amplitudes.

This modular view is much more promising than asking one symmetric base magnet to
do everything at once.

## Suggested Optimization Target For Simulation

For a fixed top `(m, mu, I_3, I_t)` and desired spin range
`Omega_spin in [Omega_lo, Omega_hi]`, optimize the magnet array for:

- large trapped spatial volume,
- large trapped phase-space volume,
- survival over a spin interval, not just at one spin,
- low sensitivity to small tilt, small launch offset, and small dipole-axis error.

A useful two-stage objective seems to be:

### Stage 1: local field-shape filtering

Filter candidate arrays by local descriptors at the intended hover point:

- `d|B|/dz = -m g / mu`
- `k_x > 0`, `k_y > 0`, `k_z > 0`
- moderate `B*`
- small central `k_i`
- large higher-order wall terms
- smooth field-direction variation

### Stage 2: full dynamics ranking

Then rank survivors by direct simulation:

- trapped for all spins in a target interval,
- trapped for randomized small perturbations in position, tilt, and spin axis,
- large escape-time statistics,
- large maximum bounded excursion before loss.

This feels much more faithful to the literature than optimizing only the static
force balance.

## Relevance To This Repository

The repo already has a useful Levitron-style free-flight path and a current
point-dipole-based preset scene.

Two caveats matter if this research turns into code:

- Point-dipole fields are good for first-pass search, but final curvature and
  stability conclusions near the hover region should be rechecked with finite
  magnet shapes. Several papers and tutorials note that the real top is not
  point-like compared to the trap size.
- The right optimization target is not just a centered equilibrium. It is a
  robustness region over position, tilt, and spin.

## Current Bottom Line

For a classical vertical Levitron, the "best" hover point is near a narrow
compromise set by on-axis field derivatives, which is why tuning is painful.

For a deliberately engineered floating top, the better target is:

- a composite static magnet array,
- producing a broad, biased 3D `|B|` minimum structure,
- with gravity offsetting the equilibrium,
- with weak central stiffness,
- steep outer walls,
- smooth field-direction texture,
- and independently tunable support gradient, bias, and lateral/vertical
  curvatures.

That is the field shape I would currently treat as the ideal design direction.
