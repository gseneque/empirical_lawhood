# SPDX-License-Identifier: CC-BY-4.0
args <- commandArgs(TRUE)
suppressPackageStartupMessages(library(plantecophys))
d <- read.csv(args[1],stringsAsFactors=FALSE)
factors <- as.numeric(strsplit(args[3],",")[[1]])
tol <- as.numeric(args[4])
check <- function(r, key) {
    leaf <- function(x) {
        v <- r; v[[key]] <- v[[key]]*x
        Photosyn(Ci=v$ci_ppm*v$pressure/100,PPFD=v$light,Tleaf=v$leaf_temperature,Patm=v$pressure,
                 Vcmax=v$vcmax,Jmax=v$jmax,Rd=v$rd,TPU=v$tpu,Tcorrect=FALSE,
                 gmeso=v$gm,Km=v$km,GammaStar=v$gamma,alpha=.24,theta=.85)
    }
    base <- leaf(1)
    # The smoothed minimum is at most each positive limiting rate. At fixed Ci
    # the other biochemical branch does not depend on the capacity being varied.
    ceiling <- min(if(key=="vcmax") base$Aj else base$Ac,base$Ap)-base$Rd
    rates <- vapply(factors,function(x) leaf(x)$ALEAF,numeric(1))
    ix <- which(is.finite(rates) & rates>=r$target)
    factor <- NA
    status <- "unresolved"
    if(length(ix)) {
        j <- ix[1]
        factor <- if(j==1) factors[1] else uniroot(function(x) leaf(x)$ALEAF-r$target,factors[c(j-1,j)],tol=1e-8)$root
        if(abs(leaf(factor)$ALEAF-r$target)<tol || j==1) status <- "reachable"
    } else if(is.finite(ceiling) && ceiling+tol<r$target && all(is.finite(rates)) && max(rates)<=ceiling+tol) status <- "excluded"
    exact <- which(is.finite(rates) & rates>=r$observed)
    exact_factor <- NA
    if(length(exact)) {
        j <- exact[1]
        exact_factor <- if(j==1) factors[1] else uniroot(function(x) leaf(x)$ALEAF-r$observed,factors[c(j-1,j)],tol=1e-8)$root
    }
    data.frame(row_id=r$row_id,capacity=key,status=status,required_factor=factor,exact_mean_factor=exact_factor,other_branch_upper=ceiling,
               limiting_margin=ceiling-r$target,target=r$target,final_uptake=tail(rates,1),
               last_step_change=diff(tail(rates,2)),numerical_plateau=abs(diff(tail(rates,2)))<=tol)
}
write.csv(do.call(rbind,lapply(seq_len(nrow(d)),function(i) do.call(rbind,lapply(c("vcmax","jmax"),function(k) check(d[i,],k))))),args[2],row.names=FALSE,na="")
