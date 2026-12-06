# SPDX-License-Identifier: CC-BY-4.0
args <- commandArgs(trailingOnly=TRUE)
src <- args[1]
out <- args[2]
suppressPackageStartupMessages(library(plantecophys))
suppressPackageStartupMessages(library(tidyr))
suppressPackageStartupMessages(library(minpack.lm))
source(file.path(src,"optifit","fitacis4.R"))
source(file.path(src,"articles","acisummary.R"))
dat <- read.csv(file.path(src,"optifit","TestCotton_3group.csv"),fileEncoding="UTF-8-BOM")
groups <- list(group1="Temperature",group2="Plant",group3="Rep")
gm <- list(cotton=list(gm_method="Quad",gm_coef0=.571,gm_coef1=-.009,gm_coef2=.000355),
           tobacco=list(gm_method="Arr2",gm25=mean(c(.1075,.095))))
# Bernacchi Table I and Sargent section 2.5, fitted at their six assay temperatures and oxygen pressure.
tk <- c(10,15,20,25,30,37) + 273.15
rg <- .00831446
inv <- (1/298.15 - 1/tk)/rg
kc <- exp(38.28 - 80.99/(rg*tk))
ko <- exp(14.68 - 23.72/(rg*tk))
effective <- lm(log(kc*(1+200/ko)) ~ inv)
enz <- list(cotton=list(K25=541.47,Ek=53.03,Gstar25=39.98,Egamma=28.11),
            tobacco=list(K25=unname(exp(coef(effective)[1])),Ek=unname(coef(effective)[2]),
                         Gstar25=37.43,Egamma=24.46))
fits <- list()
warnings_table <- list()
parameters <- list()
ids <- interaction(dat$Temperature,dat$Plant,dat$Rep,drop=TRUE)
for (g in names(gm)) for (e in names(enz)) {
    arm <- paste0(g,"-gm.",e,"-kinetics")
    settings <- c(groups,gm[[g]],enz[[e]])
    parameters[[arm]] <- data.frame(arm=arm,K25=enz[[e]]$K25,Ek=enz[[e]]$Ek,Gstar25=enz[[e]]$Gstar25,
                                   Egamma=enz[[e]]$Egamma,gm25=if(g=="tobacco") gm[[g]]$gm25 else NA)
    for (id in levels(ids)) {
        sub <- dat[ids==id,]
        msg <- character()
        f <- withCallingHandlers(do.call(fitacis4,c(list(data=sub),settings)),
              warning=function(w) {msg <<- c(msg,conditionMessage(w)); invokeRestart("muffleWarning")})
        native_id <- paste(sub$Temperature[1],sub$Plant[1],sub$Rep[1],sep="_")
        ok <- is.list(f[[1]]) && inherits(f[[1]],"acifit")
        if (ok) {
            row <- do.call(acisummary,c(list(data=sub,fits=f),groups))
            fits[[paste(arm,native_id)]] <- cbind(arm=arm,row)
        }
        warnings_table[[paste(arm,native_id)]] <- data.frame(arm=arm,ID=native_id,fit_ok=ok,
             diagnostics=paste(unique(msg),collapse=" | "),stringsAsFactors=FALSE)
    }
}
write.csv(do.call(rbind,fits),file.path(out,"native-four-arm-fits.csv"),row.names=FALSE,na="")
write.csv(do.call(rbind,parameters),file.path(out,"native-parameters.csv"),row.names=FALSE,na="")
write.csv(do.call(rbind,warnings_table),file.path(out,"native-curve-diagnostics.csv"),row.names=FALSE,na="")
# Reproduce the example literally as one batch, including the author's grouping and acisummary.
f <- do.call(fitacis4,c(list(data=dat),groups,gm$cotton,enz$cotton))
tab <- do.call(acisummary,c(list(data=dat,fits=f),groups))
write.csv(tab,file.path(out,"native-example.csv"),row.names=FALSE)
writeLines(c(capture.output(sessionInfo())),file.path(out,"cotton-R-session.txt"))
