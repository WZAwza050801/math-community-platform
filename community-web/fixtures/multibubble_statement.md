<!-- problem-markdown-v1 -->
## Which partition minimizes total interface area?

Imagine bubbles of fixed volumes. Shared walls are counted only once.

For every $n\geq 2$ and $2\leq q\leq n+2$, partition $\mathbb{R}^n$ into $q$ locally finite-perimeter cells $\Omega_1,\ldots,\Omega_q$. Give the first $q-1$ cells any positive volumes; $\Omega_q$ has infinite volume. Minimize

$$P(\Omega)=\sum_{1\leq i<j\leq q}\mathcal{H}^{n-1}(\partial^*\Omega_i\cap\partial^*\Omega_j).$$

Here $\partial^*\Omega_i$ is the reduced boundary of cell $i$; each term measures an interface.

### Conjecture

For all such $n$, $q$ and volumes, the standard $(q-1)$-bubble uniquely minimizes, up to Euclidean isometries and null sets.

### What this paper proves

The paper proves minimality and uniqueness for $2\leq q\leq\min(5,n+1)$.

### How the standard bubble is constructed

The cluster on $\mathbb{S}^n$ is formed by intersecting $\mathbb{S}^n$ with the Voronoi cells of $q$ equidistant points on $\mathbb{S}^n\subset\mathbb{R}^{n+1}$. Stereographically project it onto $\mathbb{R}^n$ from a north pole in the open cell $\Omega_q$.

### Known and open cases in the source record

The case $q=2$ is classical. The planar triple-bubble case $q=4$, $n=2$, and the equal-volume triple-bubble case in $\mathbb{R}^3$ were previously known. The source record lists $6\leq q\leq n+1$ for $n\geq 5$ and the maximal case $q=n+2$ for $n\geq 3$ as open after this paper; for $q=6$, it notes an announced minimality result without proof and without uniqueness. These are historical statements, not a claim about the current research status.
