# SPDX-License-Identifier: CC-BY-4.0
args <- commandArgs(TRUE)
load_release <- function(data) {
    e <- new.env(parent=globalenv())
    load(data,envir=e)
    for (f in c("utils.R","enzyme.R","DHScale.R","kinetics.R")) sys.source(file.path(args[1],f),e)
    e
}
old <- load_release(file.path(args[1],"sysdata.rda"))
new <- load_release(args[2])
d <- read.csv(file.path(args[1],"calls.csv"),stringsAsFactors=FALSE)
eval_call <- function(r, env) {
    abr <- r$identifier %in% env$Rubisco_abridged$identifier && r$route=="default"
    selected <- if(abr) "abridged" else "comprehensive"
    enzyme <- tryCatch(env$Enzyme(r$identifier,data=if(r$route=="default") NULL else "comprehensive"),error=identity)
    if(inherits(enzyme,"error")) return(list(value=NA,status="lookup error",source=selected,message=conditionMessage(enzyme),Kc=NA,Ko=NA,S=NA))
    fields <- list(Kc=enzyme$Kc_val,Ko=enzyme$Ko_val,S=enzyme$S_val)
    # Fixed Arrhenius slopes; 25 C is the reference temperature for the repaired measurements.
    scale <- env$new_DHScale(40,40,40,40,name="fixed 40 kJ/mol at reference temperature")
    val <- tryCatch(env$CO2_dependence(enzyme,scale,PGS=r$PGS)(r$CO2,r$O2,r$T),error=identity)
    if(inherits(val,"error")) return(c(list(value=NA,status="model error",source=selected,message=conditionMessage(val)),fields))
    c(list(value=val,status=if(is.finite(val)) "numeric" else "missing kinetic operand",source=selected,message=""),fields)
}
for(i in seq_len(nrow(d))) for(version in c("old","new")) {
    res <- eval_call(d[i,],get(version))
    for(key in names(res)) d[i,paste(version,key,sep="_")] <- res[[key]]
}
write.csv(d,args[3],row.names=FALSE,na="")
