---
schema: theorem-dependency-graph/v1

graph:
  name: companion-to-analysis
  title: "Companion to Analysis: theorem dependencies"
  variants: [minimal, full]
  layout: elk-layered
  routing: elk
  tikz_options: "x=1cm, y=1cm, >=Latex"

layout:
  direction: DOWN
  edge_routing: SPLINES
  spline_mode: CONSERVATIVE_SOFT
  label_placement: overlay
  node_size: [10.0, 3.8]
  padding: 1.2
  node_spacing: 2.2
  layer_spacing: 2.0
  edge_spacing: 0.65
  edge_node_spacing: 0.7
  elk_options:
    elk.layered.thoroughness: 10
    elk.partitioning.activate: true

styles:
  node: >-
    draw=MidnightBlue, very thick, rounded corners=3pt, fill=blue!4,
    text width=9.3cm, minimum height=3.6cm, inner sep=8pt, align=left,
    font=\normalsize
  edge: >-
    -{Latex[length=3mm,width=2mm]}, very thick, draw=MidnightBlue
  label: >-
    fill=white, fill opacity=0.94, text opacity=1, rounded corners=2pt,
    inner sep=2.5pt, align=center, font=\small

nodes:
  SUP:
    options: fill=violet!5
    partition: 0
  MVI:
    options: fill=green!5
    partition: 0
  FA:
    options: fill=yellow!10, draw=Sepia
    partition: 1
  IVT:
    options: fill=orange!7
    partition: 2

# ELK sees the complete edge superset once. Variants only control which of the
# resulting TikZ paths are visible, so node and route geometry remains stable.
edges:
  - source: FA
    target: SUP
    label: [Theorem 3.7, Exercises 3.9 or 3.10]
    variants: [minimal, full]
  - source: SUP
    target: FA
    label: [Theorem 3.15, "direct proof: Exercise 3.16"]
    variants: [full]
  - source: FA
    target: MVI
    label: [Lemma 1.45, Theorem 1.42]
    variants: [minimal, full]
  - source: MVI
    target: FA
    label: Exercise 1.54
    variants: [minimal, full]
  - source: FA
    target: IVT
    label: Theorem 1.35
    variants: [full]
  - source: IVT
    target: FA
    label: Theorem 1.53
    variants: [minimal, full]
  - source: SUP
    target: IVT
    label: Theorem 3.12
    variants: [minimal, full]
  - source: SUP
    target: MVI
    label: [Lemma 3.14, Theorem 1.42]
    variants: [full]
---

# Supremum principle {#SUP}

(Theorem 3.7.) If $A$ is a non-empty set of real numbers which is bounded above
(that is, there exists a $K$ such that $a \leq K$ for all $a \in A$), then $A$
has a supremum.

# Mean value inequality {#MVI}

If,


\begin{itemize}[
  noitemsep,
  topsep=1pt,
  leftmargin=1.25em,
  labelsep=0.4em
]
  \item $U = (\alpha, \beta) \subset \mathbb{R}$
  \item $a,b \in U : \ b > a$
  \item $f:U\to\mathbb{R}$ is differentiable with $f'(t)\leq K$ for all $t\in U$
\end{itemize}

Then,

$f(b)-f(a)\leq(b-a)K$.

# Fundamental axiom of analysis {#FA}

If $a_n \in \mathbb{R}$ for each $n \geq 1$, $A \in \mathbb{R}$,
$a_1 \leq a_2 \leq a_3 \leq \ldots$ and $a_n < A$ for each $n$, then there
exists an $a \in \mathbb{R}$ such that $a_n \to a$ as $n \to \infty$.

# Intermediate value theorem {#IVT}

(Theorem 1.35.) We work in $\mathbb{R}$. If $f:[a,b]\to\mathbb{R}$ is
continuous and $f(a)\geq0\geq f(b)$, then there exists a $c\in[a,b]$ such that
$f(c)=0$.
