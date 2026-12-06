# SPDX-License-Identifier: CC-BY-4.0
args <- commandArgs(trailingOnly=TRUE)
package_dir <- args[1]
data_script <- args[2]
out <- args[3]
names_to_repair <- read.csv(file.path(out,"curator-nine-rows.csv"),stringsAsFactors=FALSE)
load_data <- function(path) {
    env <- new.env()
    load(path,envir=env)
    as.data.frame(env$Rubisco_25C,stringsAsFactors=FALSE)
}
setwd(package_dir)
pub <- "data/Rubisco_25C.rda"
internal <- "R/sysdata.rda"
before <- load_data(pub)
stopifnot(identical(before,load_data(internal)))
stopifnot(file.copy(file.path(out,"Rubisco_kinetics_25C.corrected.csv"),
                    "inst/extdata/Rubisco_kinetics_25C.csv",overwrite=TRUE))
source("R/utils.R",local=.GlobalEnv)
usethis::proj_set(package_dir,force=TRUE)
source(data_script,local=.GlobalEnv,encoding="UTF-8")
a <- load_data(pub)
b <- load_data(internal)
stopifnot(identical(a,b),identical(names(a),names(before)),identical(a$identifier,before$identifier))
idx <- match(names_to_repair$identifier,before$identifier)
stopifnot(nrow(a)==1454L,ncol(a)==30L,length(idx)==9L,!anyNA(idx),!anyDuplicated(idx))
expected <- before
expected$Kc_val[idx] <- names_to_repair$corrected_Kc_uM
expected$S_val[idx] <- NA_real_
for (key in names(expected)) {
    if(!identical(expected[[key]],a[[key]])) stop(paste("Unexpected full-column change",key))
}
stopifnot(all(is.na(a$Ko_val[idx])))
stopifnot(file.copy(pub,file.path(out,"Rubisco_25C.rda"),overwrite=TRUE))
stopifnot(file.copy(internal,file.path(out,"sysdata.rda"),overwrite=TRUE))
writeLines(c("1454 x 30 full public and namespace objects agree; exactly 11 specified numeric cells differ.",
             capture.output(sessionInfo())),file.path(out,"native-R-session.txt"))
