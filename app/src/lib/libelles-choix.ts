// L'API donne les réponses possibles sous forme de codes. Voici comment les écrire à l'écran.

const LIBELLES: Record<string, string> = {
  oui: "Oui",
  non: "Non",
  aucun: "Aucun",
  aucune: "Aucune",
  autre: "Autre",

  // Foyer et domicile
  celibataire: "Célibataire, séparé ou divorcé",
  couple: "Couple marié ou pacsé",
  veuf: "Veuf ou veuve",
  seul: "Seul (célibataire, veuf ou divorcé)",
  marie: "Marié",
  pacs: "Pacsé",
  pacse: "Pacsé",
  concubin: "En concubinage",
  metropole: "Métropole",
  guadeloupe_martinique_reunion: "Guadeloupe, Martinique ou La Réunion",
  guyane_mayotte: "Guyane ou Mayotte",
  guadeloupe: "Guadeloupe",
  martinique: "Martinique",
  guyane: "Guyane",
  reunion: "La Réunion",
  mayotte: "Mayotte",
  plafond_atteint: "Plafond atteint (tranche pleine)",

  // Taux
  "0": "0 %",
  "11": "11 %",
  "30": "30 %",
  "36": "36 %",
  "41": "41 %",
  "45": "45 %",
  "48": "48 %",
  "56": "56 %",
  "66": "66 %",

  // Immobilier et crédit
  ancien: "Ancien",
  neuf: "Neuf",
  terrain: "Terrain",
  a_abis: "Zone A ou A bis",
  b1: "Zone B1",
  b2: "Zone B2",
  c: "Zone C",
  neuf_collectif: "Neuf, logement collectif",
  neuf_individuel: "Neuf, maison individuelle",
  ancien_travaux: "Ancien avec travaux",
  capital_initial: "Capital initial (prime constante)",
  capital_restant: "Capital restant dû (prime dégressive)",
  amortissable: "Amortissable",
  in_fine: "In fine",
  pinel: "Pinel",
  pinel_plus: "Pinel +",
  pinel_outre_mer: "Pinel outre-mer",
  denormandie: "Denormandie",
  denormandie_outre_mer: "Denormandie outre-mer",
  mensualite: "Mensualité d'un montant emprunté",
  capacite: "Capacité d'emprunt d'une mensualité",
  partiel: "Partiel, intérêts payés",
  total: "Total, intérêts capitalisés",
  raccourcir_duree: "Raccourcir la durée, même mensualité",
  baisser_echeance: "Baisser la mensualité, même durée",
  interets_payes: "Payés chaque mois",
  franchise_totale: "Capitalisés, payés à la vente",
  residence_principale: "Résidence principale",
  premiere_cession_remploi: "Première vente, prix réemployé dans la résidence principale",
  moins_de_15000: "Vente de 15 000 € au plus",
  retraite_invalide: "Retraité ou invalide aux revenus modestes",
  expropriation: "Expropriation, indemnité réemployée",

  // Profession
  president_sas: "Président de SAS ou de SASU",
  gerant_majoritaire: "Gérant majoritaire de SARL ou d'EURL",
  ei_ir: "Entreprise individuelle à l'impôt sur le revenu",
  ei_is: "Entreprise individuelle à l'impôt sur les sociétés",
  commerciale: "Commerciale",
  artisanale: "Artisanale",
  liberale: "Libérale non réglementée",
  quatrieme_annee_et_plus: "Quatrième année et suivantes",
  troisieme_annee: "Troisième année civile",
  deux_premieres_annees: "Deux premières années",
  carmf: "CARMF (médecins)",
  carpimko: "CARPIMKO (auxiliaires médicaux)",
  carcdsf_dentiste: "CARCDSF (chirurgiens-dentistes)",
  carcdsf_sage_femme: "CARCDSF (sages-femmes)",
  cavp: "CAVP (pharmaciens)",
  cnbf: "CNBF (avocats)",
  cavec: "CAVEC (experts-comptables)",
  cipav: "CIPAV",
  carpv: "CARPV (vétérinaires)",
  cavamac: "CAVAMAC (agents d'assurance)",
  cprn: "CPRN (notaires)",
  cavom: "CAVOM (officiers ministériels)",
  autre_section: "Autre caisse",
  secteur_1: "Secteur 1",
  secteur_2: "Secteur 2",
  non_conventionne: "Non conventionné",
  salarie: "Salarié du privé",
  tns: "Indépendant",
  independant: "Artisan, commerçant ou gérant majoritaire",
  profession_liberale: "Profession libérale réglementée",
  fonctionnaire: "Fonctionnaire titulaire",
  dirigeant_assimile: "Dirigeant assimilé salarié",
  sans_activite: "Sans activité ou retraité",
  sedentaire: "Sédentaire",
  active: "Active",
  etat: "État",
  territoriale: "Territoriale",
  hospitaliere: "Hospitalière",

  // Prévoyance
  maladie: "Maladie ordinaire",
  affection_longue_duree: "Affection de longue durée",
  accident_travail: "Accident du travail ou maladie professionnelle",
  TA: "Tranche A",
  "TA+TB": "Tranches A et B",
  "TA+TB+TC": "Tranches A, B et C",

  // Retraite et épargne
  taux_seul: "Taux seul",
  taux_duree: "Taux et durée d'assurance",
  assurance: "PER assurance",
  compte_titres: "PER compte-titres",
  retraite: "Retraite",
  accident_de_la_vie: "Accident de la vie (déblocage anticipé)",
  moins_de_4_ans: "Moins de 4 ans",
  entre_4_et_8_ans: "Entre 4 et 8 ans",
  plus_de_8_ans: "Plus de 8 ans",
  montant: "D'un montant choisi",
  optimise_abattement: "Sous l'abattement annuel, sans impôt sur le revenu",
  montant_fixe: "D'un montant fixe chaque année",
  epuisement: "Tout le capital, jusqu'à l'âge cible",
  revenu_seul: "Le rendement seul, capital transmis",
  capital_prive: "Un capital privé",
  per_versements_non_deduits: "Un PER, versements non déduits",
  per_versements_deduits: "Un PER, versements déduits",
  rente_du_capital: "La rente d'un capital",
  capital_necessaire: "Le capital pour une rente visée",
  conjoint: "Conjoint marié",
  partenaire_pacs: "Partenaire de Pacs",
  ligne_directe: "Parent en ligne directe (enfant, parent)",
  capital_final: "Capital au terme",
  versement: "Versement mensuel",
  taux: "Taux annuel",
  duree: "Durée",

  // Revenus et titres
  dividendes: "Dividendes",
  plus_value: "Plus-value de cession",
  interets: "Intérêts",
  parts_sociales: "Parts sociales (SARL, SNC, SCI)",
  actions: "Actions (société par actions)",
  preponderance_immobiliere: "Société à prépondérance immobilière",

  // Transmission
  enfant: "Enfant",
  epoux_pacs: "Époux ou partenaire de Pacs",
  petit_enfant: "Petit-enfant",
  arriere_petit_enfant: "Arrière-petit-enfant",
  frere_soeur: "Frère ou sœur",
  neveu_niece: "Neveu ou nièce",
  parent_4e_degre: "Parent jusqu'au 4e degré",
  communaute_legale: "Communauté réduite aux acquêts",
  separation_biens: "Séparation de biens",
  separation_biens_societe_acquets: "Séparation de biens avec société d'acquêts",
  participation_acquets: "Participation aux acquêts",
  participation_acquets_franco_allemande: "Participation aux acquêts franco-allemande",
  communaute_universelle: "Communauté universelle",
  communaute_universelle_attribution_integrale: "Communauté universelle, attribution intégrale",
  regime_etranger: "Régime étranger",
  reprise_selon_la_loi: "Reprise selon la loi",
  reprise_exclue: "Reprise exclue par le contrat",
  titulaire: "Client",
  co_titulaire: "Conjoint",
  commune: "Commune ou indivise",
  propre_client: "Propre au client",
  propre_conjoint: "Propre au conjoint",
  usufruit_total: "Usufruit de la totalité",
  quart_pleine_propriete: "Quart en pleine propriété",
  quart_pp_trois_quarts_usufruit: "Un quart en pleine propriété, trois quarts en usufruit",
  quotite_disponible_pp: "Quotité disponible en pleine propriété",
  conjoint_puis_enfants: "Le conjoint, à défaut les enfants",
  enfants: "Les enfants",
  demembree: "Démembrée : usufruit au conjoint, nue-propriété aux enfants",
  concubin_puis_enfants: "Le concubin désigné, à défaut les enfants",
  heritiers: "Les héritiers, selon leurs parts",
  client_d_abord: "Le client",
  conjoint_d_abord: "Le conjoint",
  usufruit: "Usufruit",
  nue_propriete: "Nue-propriété",
  divorce_pacs: "Divorce ou rupture de Pacs",
  donation_simple: "Donation simple",
  donation_partage: "Donation-partage",
};

// Le même code ne se lit pas pareil dans tous les champs.
const LIBELLES_DU_CHAMP: Record<string, string> = {
  "inconnue.capital_initial": "Capital de départ",
  "mode.total": "Rachat total",
  "cas.residence_principale": "Achat de la résidence principale",
  "lien.autre": "Autre lien, ou aucun",
  "lien_reversataire.autre": "Autre lien, ou aucun",
  "lien_legataire_client.autre": "Autre lien, ou aucun",
  "lien_legataire_conjoint.autre": "Autre lien, ou aucun",
  "primes_apres_septembre_2017.oui": "Oui, toutes",
  "primes_apres_septembre_2017.non": "Non, toutes avant",
};

/** `choix` : toutes les réponses du champ. Face à « Indépendant » (`tns`), « Salarié » suffit. */
export function libelleDuChoix(cle: string, code: string, choix: string[] = []): string {
  if (code === "salarie" && choix.includes("tns")) return "Salarié";
  return LIBELLES_DU_CHAMP[`${cle}.${code}`] ?? LIBELLES[code] ?? enClair(code);
}

type ChampSituation = { cle: string; choix: string[] };
/** Vrai si la liste des situations n'a pas de réponse pour un veuf. */
const sansVeuf = ({ cle, choix }: ChampSituation) => cle === "situation" && choix.includes("celibataire") && !choix.includes("veuf");
// Espaces insécables : un guillemet ne reste pas seul en bout de ligne.
const motCelibataire = ({ cle, choix }: ChampSituation) => `«\u00a0${libelleDuChoix(cle, "celibataire", choix)}\u00a0»`;

export const noteVeufSansEnfant = (champ: ChampSituation): string | null =>
  sansVeuf(champ) ? `Veuf sans enfant à charge : choisissez ${motCelibataire(champ)}.` : null;

export const noteVeufAvecEnfant = (champ: ChampSituation): string | null =>
  sansVeuf(champ)
    ? `Veuf avec enfant à charge : choisissez ${motCelibataire(champ)} et saisissez le nombre de parts (2,5 avec un enfant, 3 avec deux). L'impôt affiché est alors souvent surestimé. Pour l'impôt exact, utilisez le diagnostic complet.`
    : null;

/** Un code encore sans libellé reste lisible : « bail_rural » donne « Bail rural ». */
function enClair(code: string): string {
  const texte = code.replaceAll("_", " ");
  return texte.charAt(0).toUpperCase() + texte.slice(1);
}

export const aUnLibelle = (code: string): boolean => code in LIBELLES;
