# Contrôle croisé en R : GLM fréquence sur freMTPL2 (CASdatasets) et comparaison aux relativités Python.
# install.packages(c("arrow", "dplyr")) ; le package CASdatasets n'est pas requis : on lit le parquet
# téléchargé par `iard data download`.
library(arrow)
library(dplyr)

freq <- read_parquet("data/raw/casdatasets/freMTPL2freq.parquet") |>
  mutate(Exposure = pmin(Exposure, 1), ClaimNb = pmin(ClaimNb, 4),
         DrivAgeBin = cut(DrivAge, c(18, 21, 25, 30, 40, 50, 60, 70, 80, Inf), right = FALSE),
         BMBin = cut(BonusMalus, c(50, 51, 60, 70, 80, 90, 100, 125, Inf), right = FALSE))

fit <- glm(ClaimNb ~ DrivAgeBin + BMBin + VehGas + Area + offset(log(Exposure)),
           family = poisson(), data = freq)
summary(fit)

py <- read.csv(list.files("outputs", pattern = "auto_frequence_relativites_glm.csv", recursive = TRUE, full.names = TRUE)[1])
print(head(py, 20))
cat("Déviance R :", deviance(fit), "\n")
