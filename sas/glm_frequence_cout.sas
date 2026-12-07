/* ---------------------------------------------------------------------------------------------
   Réplication SAS du GLM fréquence x coût (contrôle croisé Python <-> SAS).
   Entrées : `iard run-real --export-bases --name reel` produit outputs/reel/base_fremtpl2.csv
             et outputs/reel/sinistres_fremtpl2.csv.
   --------------------------------------------------------------------------------------------- */
%let chemin = C:\projets\pricing-iard-pro-agri\outputs\reel;

proc import datafile="&chemin.\base_fremtpl2.csv" out=work.base dbms=csv replace;
  guessingrows=max;
run;

proc import datafile="&chemin.\sinistres_fremtpl2.csv" out=work.sinistres dbms=csv replace;
  guessingrows=max;
run;

data work.base;
  set work.base;
  log_expo = log(max(exposition, 1e-6));
run;

/* Fréquence : Poisson, lien log, offset log(exposition) ; références = modalités les plus exposées */
proc genmod data=work.base;
  class vehpower_bin(ref='6-7') vehage_bin(ref='1-2') drivage_bin(ref='40-50') bonusmalus_bin(ref='50-51')
        density_bin(ref='100-250') vehbrand(ref='B12') vehgas(ref='Regular') area(ref='C') zone(ref='3') / param=ref;
  model nb_sinistres = vehpower_bin vehage_bin drivage_bin bonusmalus_bin density_bin vehbrand vehgas area zone
        / dist=poisson link=log offset=log_expo type3;
  ods output ParameterEstimates=work.coef_frequence Type3=work.type3_frequence;
run;

/* Coût moyen : Gamma, lien log, sur les sinistres écrêtés */
proc genmod data=work.sinistres;
  class vehage_bin drivage_bin bonusmalus_bin vehgas zone / param=ref;
  model charge_ecretee = vehage_bin drivage_bin bonusmalus_bin vehgas zone / dist=gamma link=log type3;
  ods output ParameterEstimates=work.coef_cout;
run;

data work.relativites;
  set work.coef_frequence;
  relativite = exp(estimate);
run;
