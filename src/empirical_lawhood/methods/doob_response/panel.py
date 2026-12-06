# SPDX-License-Identifier: MPL-2.0
"""Interval assessment on an explicitly identified finite response quotient."""

from dataclasses import dataclass
import numpy as np
from flint import arb, arb_mat, ctx, fmpq, fmpq_mat

from .enclosures import ball, binary_enclosure, frobenius_bound, precision_lock


def rational(x):
    return x if isinstance(x, fmpq) else fmpq(*float(x).as_integer_ratio())


def null_basis(matrix):
    """Exact rational kernel of the supplied rows. Never threshold a small eigenvalue."""
    rows = np.asarray(matrix, dtype=object)
    n = rows.shape[1]
    if not len(rows):
        return np.eye(n, dtype=int).astype(object)
    rr, rank = fmpq_mat([[rational(x) for x in row] for row in rows]).rref()
    pivots = [next(j for j in range(n) if rr[i,j]) for i in range(rank)]
    basis = []
    for j in sorted(set(range(n))-set(pivots)):
        v = [fmpq(int(h == j)) for h in range(n)]
        for i, pivot in enumerate(pivots):
            v[pivot] = -rr[i,j]
        basis.append(v)
    return np.array(basis, dtype=object).reshape(-1,n)


def _axes(nulls, n):
    if not len(nulls):
        return list(range(n))
    rr, rank = fmpq_mat([[rational(x) for x in row] for row in nulls]).rref()
    pivots = {next(j for j in range(n) if rr[i,j]) for i in range(rank)}
    return sorted(set(range(n))-pivots)


def _psd(block):
    a = block.copy()
    for j in range(len(a)):
        pivot = a[j,j]
        if pivot < 0:
            return "INCONSISTENT"
        if pivot.is_zero() and all(x.is_zero() for x in a[j+1:,j]):
            continue
        if not pivot > 0:
            return "UNRESOLVED"
        for i in range(j+1,len(a)):
            for k in range(i,len(a)):
                a[i,k] = a[k,i] = a[i,k]-a[i,j]*a[k,j]/pivot
    return "FINITE"


def _cost(c, r, axes):
    if not axes:
        return np.full((r.shape[1], r.shape[1]), arb(0), dtype=object)
    lhs = arb_mat(c[np.ix_(axes, axes)].tolist())
    rhs = arb_mat(r[axes,:].tolist())
    val = rhs.transpose()*lhs.solve(rhs)
    return np.asarray(val.tolist(), dtype=object)


@dataclass(frozen=True)
class PanelAdmissibility:
    status: str
    reason: str
    restricted_cost: np.ndarray | None
    cost_interval: tuple | None
    rank: int | None
    scaled_spectrum: np.ndarray
    rank_threshold: float
    range_residual: np.ndarray
    null_witness: np.ndarray | None
    direction_witness: np.ndarray | None
    block_spectrum: np.ndarray | None
    schur_covariance: np.ndarray | None
    schur_cost: np.ndarray | None
    score_range_residual: np.ndarray | None
    observable_scales: tuple
    direction_scales: tuple
    covariance_error: float | None
    response_error: float | None
    cost_error: float | None


def panel_admissibility(cd, response, *, units, cost=None, direction_units=None, rtol=1e-11,
                        covariance_error=None, response_error=None, cost_error=None, exact_null=False,
                        observable_nulls=(), score_nulls=(), joint_nulls=()):
    """Matrix error inputs are native entrywise radii. Scalar errors enclose the scaled spectral norm.

    Independent structural identities are rows in native coordinates. With exact operands
    rational elimination identifies any further nulls. Missing uncertainty stays unknown.
    """
    c, r = np.asarray(cd,dtype=float), np.asarray(response,dtype=float)
    sc = np.array(units,dtype=float)
    if sc.ndim != 1 or c.shape != (len(sc),len(sc)) or r.ndim != 2 or r.shape[0] != len(sc):
        raise ValueError("invalid finite panel axes")
    n, k = r.shape
    d = np.ones(k) if direction_units is None else np.array(direction_units,dtype=float)
    if (not n or not k or d.shape != (k,) or min(sc)<=0 or min(d)<=0 or not 0 < rtol < 1
            or not all(np.isfinite(v).all() for v in (c,r,sc,d))):
        raise ValueError("invalid finite panel scales or entries")
    info = None if cost is None else np.asarray(cost,dtype=float)
    if info is not None and (info.shape != (k,k) or not np.isfinite(info).all()):
        raise ValueError("invalid score cost")
    def scaled(mat, error, left, right):
        center = np.empty(mat.shape,dtype=object)
        interval = center.copy()
        radii = np.zeros(mat.shape)
        e = np.asarray(error,dtype=float) if error is not None else None
        if e is not None and (e.shape not in ((),mat.shape) or (e<0).any() or not np.isfinite(e).all()):
            raise ValueError("invalid numerical enclosure")
        for (i,j), x in np.ndenumerate(mat):
            f = left[i]*right[j]
            center[i,j] = rational(x)*f
            rad = arb(0) if e is None else ball(e.item()) if not e.ndim else ball(e[i,j])*arb(abs(f))
            interval[i,j] = arb(center[i,j]) + arb(0,rad)
            radii[i,j] = float(np.nextafter(float(rad.upper()),np.inf)) if not rad.is_zero() else 0.
        return center, interval, None if e is None else frobenius_bound(radii)
    with precision_lock, ctx.workprec(192):
        scales = [1/rational(x) for x in sc]
        directions = [rational(x) for x in d]
        ce, C, ec = scaled(c,covariance_error,scales,scales)
        re, R, er = scaled(r,response_error,scales,directions)
        ie, I, ei = (None,None,None) if info is None else scaled(info,cost_error,directions,directions)
        def mid(x):
            return np.array([[float(v.mid()) for v in row] for row in x])
        eig = np.linalg.eigvalsh(mid(C))
        cutoff = rtol*max(abs(eig))
        rank = point = bounds = witness = direction = block = schur_c = schur_i = sres = None
        resid = np.zeros(r.shape)
        def result(status, reason):
            return PanelAdmissibility(status,reason,point,bounds,rank,eig,cutoff,resid,witness,direction,
                                      block,schur_c,schur_i,sres,tuple(sc),tuple(d),ec,er,ei)
        if ec is None or er is None or (info is not None and ei is None):
            return result("UNRESOLVED","a required numerical error enclosure is missing")
        for mat in (C,I):
            if mat is None:
                continue
            for i in range(len(mat)):
                for j in range(i):
                    if not mat[i,j].overlaps(mat[j,i]):
                        return result("INCONSISTENT","symmetric entries have disjoint intervals")
                    mat[i,j] = mat[j,i] = mat[i,j].intersection(mat[j,i])
        def basis(explicit, mat, exact, factors):
            raw = [[rational(x)/f for x,f in zip(row,factors,strict=True)] for row in explicit]
            if exact:
                raw.extend(null_basis(mat).tolist())
            return np.asarray(raw,dtype=object).reshape(-1,len(factors))
        left = basis(observable_nulls,ce,ec==0,scales)
        right = basis(score_nulls,ie,info is not None and ei==0,directions)
        # These certificates apply to all joint blocks, not merely to their diagonal block.
        jnull = basis(joint_nulls,None,False,scales+directions)
        def overlap(matrix, v):
            return np.array([sum(x*arb(y) for x,y in zip(row,v,strict=True)) for row in matrix],dtype=object)
        def in_joint_span(v):
            if not len(jnull):
                return False
            return len(_axes([*jnull,v],n+k)) == len(_axes(jnull,n+k))
        for side, nulls, square, cross in (("observable",left,C,R.T),("score",right,I,R)):
            for v in nulls:
                if not all(x.contains(0) for x in overlap(square,v)):
                    return result("INCONSISTENT","structural null conflicts with its diagonal block")
                ov = overlap(cross,v)
                bad = [j for j,x in enumerate(ov) if not x.contains(0)]
                if bad:
                    if side=="observable":
                        witness = np.array([float(arb(x)) for x in v])/sc
                        direction = np.eye(k)[bad[0]]*d
                        return result("UNBOUNDED","identified observable null with a signed response")
                    direction = np.array([float(arb(x)) for x in v])*d
                    witness = np.eye(n)[bad[0]]/sc
                    return result("INCONSISTENT","identified zero-cost score with a signed response")
                full = np.r_[v,np.zeros(k)] if side=="observable" else np.r_[np.zeros(n),v]
                if not all(x.is_zero() for x in ov) and not in_joint_span(full):
                    return result("UNRESOLVED","response compatibility on a structural null is uncertain")
        ca, ia = _axes(left,n), _axes(right,k)
        ch = C[np.ix_(ca,ca)]
        status = _psd(ch)
        if status!="FINITE":
            return result(status,"observable quotient positivity is unproved or contradicted")
        if not len(left) and ec and np.any(abs(eig-cutoff)<=ec):
            return result("UNRESOLVED","uncertain covariance straddles the selected rank resolution")
        try:
            panel_cost = _cost(C,R,ca)
        except (ValueError,ZeroDivisionError):
            return result("UNRESOLVED","interval solve cannot separate the observable quotient")
        if I is not None:
            joint = np.block([[C,R],[R.T,I]])
            block = np.linalg.eigvalsh(mid(joint))
            all_nulls = [*jnull,*[np.r_[v,np.zeros(k)] for v in left],*[np.r_[np.zeros(n),v] for v in right]]
            if not (ec or er or ei):
                all_nulls.extend(null_basis(np.block([[ce,re],[re.T,ie]])))
            for v in all_nulls:
                if not all(x.contains(0) for x in overlap(joint,v)):
                    return result("INCONSISTENT","joint null conflicts with supplied blocks")
            axes = _axes(all_nulls,n+k)
            status = _psd(joint[np.ix_(axes,axes)])
            if status!="FINITE":
                return result(status,"joint positivity and the two Schur bounds are unresolved or contradicted")
            try:
                sres = np.zeros(r.shape)
                schur_c = mid(C-_cost(I,R.T,ia))
                schur_i = mid(I-panel_cost)
            except (ValueError,ZeroDivisionError):
                return result("UNRESOLVED","score quotient inversion is uncertain")
        rank = len(ca)
        for (i,j), x in np.ndenumerate(panel_cost):
            panel_cost[i,j] = x/arb(directions[i]*directions[j])
        point, errors = binary_enclosure(panel_cost)
        bounds = (np.nextafter(point-errors,-np.inf),np.nextafter(point+errors,np.inf))
        return result("FINITE","verified on the identified finite quotient")
