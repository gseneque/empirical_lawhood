# SPDX-License-Identifier: CC-BY-4.0
# This file receives covariates and frozen capacities. Uptake and same-leaf isotope estimates are withheld.
args <- commandArgs(trailingOnly=TRUE)
suppressPackageStartupMessages(library(plantecophys))
d <- read.csv(args[1], stringsAsFactors=FALSE, na.strings=c("", "NA"))
predict_leaf <- function(i) {
    r <- d[i,]
    if (!is.finite(r$leaf_temperature)) {
        return(list(predicted=NA_real_, ci_ubar=NA_real_, status="assigned plant with no chamber measurements"))
    }
    if (!is.finite(r$vcmax)) {
        return(list(predicted=NA_real_, ci_ubar=NA_real_, status="outside capacity temperature support"))
    }
    uptake <- function(ci) {
        Photosyn(Ci=ci, PPFD=r$light, Tleaf=r$leaf_temperature, Patm=r$pressure,
                 Vcmax=r$vcmax, Jmax=r$jmax, Rd=r$rd, TPU=r$tpu, Tcorrect=FALSE,
                 gmeso=r$gm, Km=r$km, GammaStar=r$gamma, alpha=.24, theta=.85)$ALEAF
    }
    if (is.finite(r$ci_ppm)) {
        ci <- r$ci_ppm*r$pressure/100
    } else {
        # gsw is mol water m-2 s-1. Solve the steady-state CO2 drawdown in mixing-ratio units.
        mismatch <- function(ci) ci - (r$ca_ppm-uptake(ci)/(r$gsw/1.6))*r$pressure/100
        ci <- uniroot(mismatch,c(0,r$ca_ppm*r$pressure/100+150),tol=1e-8)$root
    }
    value <- uptake(ci)
    if (!is.finite(value)) stop("non-finite assimilation")
    list(predicted=value, ci_ubar=ci, status="scored")
}
predictions <- lapply(seq_len(nrow(d)),function(i) {
    res <- tryCatch(predict_leaf(i),error=function(e)
        list(predicted=NA_real_, ci_ubar=NA_real_, status=paste("numerical failure",conditionMessage(e))))
    data.frame(row_id=d$row_id[i], predicted=res$predicted, ci_ubar=res$ci_ubar, status=res$status)
})
write.csv(do.call(rbind,predictions),args[2],row.names=FALSE,na="")
