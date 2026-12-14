# /////////////////////////////////////////////////////////////////////////////
# Carlos Rodriguez PhD. CU Anschutz Department of Family Medicine
# Description
# must run extract_patient_survey.py first
# then run enrollment_management.py because it's a dependency since it 
# classifies which patients are enrolled/not enrolled etc.
# /////////////////////////////////////////////////////////////////////////////
import os
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

# //////////////////////// Import raw .csv REDCap data ////////////////////////
# Ensure working directory is the project root
if Path.cwd() != Path("d:/ahrq_long_covid"):
    os.chdir("d:/ahrq_long_covid")

# Set the file path to the most recent data pull
file_path = max(Path("./patient-pipeline/data/raw/patient_survey").glob("*.csv"))

# Import all columns as string and set NAs to blank values
data = pd.read_csv(file_path, keep_default_na=False, na_values=[''])

# Set record_id to numeric
# data["record_id"] = pd.to_numeric(data["record_id"])

# Load the enrollment management file
enroll_path = max(Path("./patient-pipeline/data/clean/management/").glob("*.csv"))

enrollment = pd.read_csv(enroll_path)


# ///////////////////////////// Data preparation //////////////////////////////

# Rename the misspelled columns
data = data.rename(columns={"dsiability": "disability"})
data = data.rename(columns={"utlities": "utilities"})


# Set timepoint variables
timepoint_map = {
    "t5_survey": 5,
    "t4_survey": 4,
    "t3_survey": 3,
    "t2_survey": 2,
    "consent_and_t1_sur": 1,
}

data["timepoint"] = data["redcap_event_name"].map(timepoint_map)

# Create a copy of the raw data
data_raw = data.copy()

# Filter the raw patient survey to only those that have consented using the
# enrollment management data set
enrollment_ids = enrollment.loc[
  enrollment["consented"] == "Yes",
  "record_id"]

data = data.loc[
  data["record_id"].isin(enrollment_ids),
  :]

# Fill values for pcc_or_mdc and site_name
data[["pcc_or_mdc", "site_name"]] = (
    data.groupby("record_id")[["pcc_or_mdc", "site_name"]]
    .transform(lambda s: s.bfill().ffill())
)

# Check for missing values.
# data.groupby("record_id").head()["site_name"].value_counts()

# Rename pcc_or_mdc to site type which is more intuitive
data = data.rename(columns={"pcc_or_mdc": "site_type"})

# Set missing to "Unknown" in site_type
data[["site_type", "site_name"]] = (
  data[["site_type", "site_name"]]
  .fillna("Unknown")
)

# Patient demographics --------------------------------------------------------
# Group age as a categorical variable
data["age_group"] = pd.cut(
    data["patient_age"],
    bins=[18, 35, 65, float("inf")],
    labels=["18-34", "35-64", "65+"],
    right=False
)

# Gender group, if the value is not in the list, leave as is otherwise set to
# "Unknown". Default behavior of where is to keep values as is where condition
# is met, otherwise may contain potentially identifiable information
data["gender_group"] = (
  data["patient_gender"]
  .where(~data["patient_gender"].isin(
    ["Non-binary", "Prefer not to answer", "Transgender Male", 
    "Transgender Female", "Other, please describe"]
    ), 
    "Unknown/Other")
  )

# Set a categorical race group
# Could be accomplished by pulling numerical data for more than 1 race and label data for coalescing
# Define the patient_race___* columns, range(1,8) states 1 through up to but not including 8
race_cols = [f"patient_race___{i}" for i in range(1, 8)]

# Sum of all race flags (1 = selected)
data["mt1_race"] = data[race_cols].sum(axis=1)

# Recode each race column to its label or NaN
race_labels = {
    "patient_race___1": "African American or Black",
    "patient_race___2": "American Indian/Alaska Native",
    "patient_race___3": "Asian",
    "patient_race___4": "Native Hawaiian/Other Pacific Islander",
    "patient_race___5": "White",
    "patient_race___6": "Other",
    "patient_race___7": "Prefer not to answer",
}

# For each col and label, set the value to the label if it equals 1
for col, label in race_labels.items():
    data[col] = data[col].map({1: label})

# Coalesce: take first non-null value across race columns
data["race"] = data[race_cols].bfill(axis=1).iloc[:, 0]

# Override race with "More than one race" if more than one selected
# .where keeps values where the condition is met, and changes those where it is
# not
data["race"] = data["race"].where(data["mt1_race"] <= 1, "More than one race")

# Override with Hispanic/Latino if applicable
data["race"] = data["race"].where(data["patient_ethn"] != "Hispanic or Latino", "Hispanic or Latino")

race_data = data[["record_id", "timepoint"] + race_cols + ["patient_race_other", "patient_ethn", "race"]]

# Fill age, gender, and age_group so that each timepoint maintains demographic
# information.
# Gather the demographic columns to fill, from patient_age:patient_demographics_complete
demographic_cols = data.loc[
  :, 
  "patient_age":"patient_demographics_complete"].columns.tolist()

# Gather the created demographic columns from age_group:race
demographic_cols_created = data.loc[:, "age_group":"race"].columns.tolist()

# Combine the columns to fill
cols_to_fill = demographic_cols + demographic_cols_created

# Fill in the demographic columns
data[cols_to_fill] = (
    data.groupby("record_id")[cols_to_fill]
    .transform(lambda s: s.bfill().ffill())
)

# Clear workspace
del(race_cols, race_labels, cols_to_fill)


# The following are columns that are select all that apply
# TBD how to work with them, either leave as is, or create collapsed versions
# Insurance

# Education

# Marital status

# Employment status pre-covid

# Current employment status

# Patient clinical questions --------------------------------------------------

# Subset the columns and rows for t1 PCQ
pcq_t1_all_cols = (
  ["record_id", "timepoint"] + 
   data.loc[:, "months_symps":"therapies___21"].columns.tolist()
)

pcq_t1 = (
    data
    .loc[data["timepoint"] == 1, pcq_t1_all_cols]
    .drop(columns=["conditions_other", "other_med"])
)

# Subset the columns and rows for t5 PCQ
pcq_t5_all_cols = (
  ["record_id", "timepoint"] + 
   data.loc[:, "months_symps_t5":"therapies_t5___21"].columns.tolist()
)

pcq_t5 = (
  data
  .loc[data["timepoint"] == 5, pcq_t5_all_cols]
  .drop(columns=["conditions_other_t5", "other_med_t5"])
)

# After subsetting pcq t1 and t5, drop the columns from the primary data frame
# index 2 through 41, since the index is from 0 to 40, need 41 to index up to,
# but not including 41
data = data.drop(columns = pcq_t1.columns.tolist()[2:41] + pcq_t5.columns.tolist()[2:41])

# harmonize the names of t1 and t5 pcq data frames
pcq_t5.columns = pcq_t1.columns.tolist()

# Merge back into the primary data frame
data = data.merge(
  pd.concat([pcq_t1, pcq_t5], axis = 0),
  on = ["record_id", "timepoint"],
  how = "left"
)

# clear workspace variables
del(pcq_t1, pcq_t5, pcq_t1_all_cols, pcq_t5_all_cols)

# Current Diagnosis
data["lcdiagnosis"] = data["lcdiagnosis"].map({"Yes": 1}).fillna(0)

# Convert the Checked/Unchecked columns to 1 and 0
# Conditions
# Medications
# Therapies
checked_cols = (
  data.loc[:, "conditions___1":"conditions___14"].columns.tolist() +
  data.loc[:, "medications___1":"medications___13"].columns.tolist() +
  data.loc[:, "therapies___13":"therapies___21"].columns.tolist()
)

data[checked_cols] = (
  data[checked_cols]
  .apply(lambda col: col.map({"Checked": 1}).fillna(0))
)

del(checked_cols)


# PROMIS ----------------------------------------------------------------------
# Prep the promis variables. For t1, the names of the columns do not match with
# the columns in the scoring guide. The following code chunk is designed to 
# harmonize the names of the RedCap variables with those in the scoring guide. 
# In addition, labeled variables are converted to numerical for the calculation
# of the raw scores, and other variables are cleaned up

# PROMIS v1 and v2 only differ in their headers displayed in RedCAP, and are
# administered as different instruments in RedCAP, but represent the same items.

# There are separate instruments for T1(_v1), T2-T4(_v2), and T5(_t5).

# Promis fields differ from promis scoring guide, this code chunk harmonizes
# the fields to the scoring guide for fields 1:6, but field 7 needs to be
# renamed to 6.

# Promis 1 through 5, 9, and 6, for the t1, t2:t4, and t5 versions
promis_set_1 = {
  "1":"1", 
  "2":"2", 
  "3":"3", 
  "4":"4", 
  "5":"5", 
  "6":"9", 
  "7":"6"}

# For every item pair in promis_set_1, concatenate the multiple columns that 
# correspond to a single promis item, coalesce, and set as a new variable
for p, out in promis_set_1.items():
  var_1 = "promis_global0" + p
  var_2 = "promis_global0" + p + "_v2"
  var_3 = "promis_global0" + p + "_t5"
  var_4 = "promis_" + out

  data[var_4] = (pd.concat(
    [data[var_1], data[var_2], data[var_3]], axis = 1)
    .bfill(axis = 1)
    .iloc[:, 0]
  )

# promis 7, 8, and 10 have a different naming scheme. This chunk converts the
# character field names to a consistent scheme.
promis_set_2 = {"avg_pain":"promis_7", "avg_fatigue":"promis_8", "bothered":"promis_10"}

for p, out in promis_set_2.items():
  var_1 = p
  var_2 = p + "_v2"
  var_3 = p + "_t5"
  var_4 = out

  data[var_4] = (pd.concat(
    [data[var_1], data[var_2], data[var_3]], axis = 1)
    .bfill(axis = 1)
    .iloc[:, 0]
  )

# Reorder the promis columns
col = data.columns[-5] # move promis_9 to the end
data = data[[c for c in data.columns if c != col] + [col]]

col = data.columns[-2] # move promis_10 to the end
data = data[[c for c in data.columns if c != col] + [col]]

# Convert promis columns 2 through 6 to numeric
promis_num_cols = [f"promis_{i}" for i in range(2, 7)]

data[promis_num_cols] = (
  data[promis_num_cols]
  .apply(lambda col: pd.to_numeric(col.str[0], errors="coerce"))
)

# promis 7
promis_7_map = {
    "0 No pain": 5,
    "1": 4, "2": 4, "3": 4,
    "4": 3, "5": 3, "6": 3,
    "7": 2, "8": 2, "9": 2,
    "10 Worst pain imagin-able": 1,
}

data["promis_7"] = data["promis_7"].map(promis_7_map)

# promis 8
promis_8_map = {
  "None": 5,
  "Mild": 4,
  "Moderate": 3, 
  "Severe": 2,
  "Very severe": 1
}

data["promis_8"] = data["promis_8"].map(promis_8_map)

# promis 10
promis_10_map = {
  "Never": 5,
  "Rarely": 4,
  "Sometimes": 3, 
  "Often": 2,
  "Always": 1
}

data["promis_10"] = data["promis_10"].map(promis_10_map)

# promis 1 and 9: remove the text to keep the numeric value
levels = ["Excellent", "Very good", "Good", "Fair", "Poor"]

for col in ["promis_1", "promis_9"]:
    data[col] = pd.Categorical(
        data[col].str.replace(r"^[^-]*-\s*", "", regex=True).str.strip(),
        categories=levels,
        ordered=True,
    )

# Calculate the global physical and mental health scores
data["promis_global_phys"] = (
  data[["promis_7", "promis_6", "promis_3", "promis_8"]].sum(axis=1)
)

data["promis_global_ment"] = (
  data[["promis_2", "promis_4", "promis_5", "promis_10"]].sum(axis=1)
)

# Remove the columns that are no longer needed
prefixes = ("promis_global0", "avg_pain", "bothered", "avg_fatigue")
drop_cols = [c for c in data.columns if c.startswith(prefixes)]
data = data.drop(columns=drop_cols)

# Load the t-score tables
promis_global_pht = (
  pd.read_csv("D:\\ahrq_long_covid\\patient-pipeline\\config\\promis_phys_t-score_table.csv")
  .drop(columns = "SE")
)

promis_global_mht = (
  pd.read_csv("D:\\ahrq_long_covid\\patient-pipeline\\config\\promis_ment_t-score_table.csv")
  .drop(columns = "SE")
)

# Merge in global physical health scores
data = (data.merge(
  promis_global_pht, 
  left_on = "promis_global_phys",
  right_on = "Raw Summed Score",
  how = "left")
  .rename(columns={"T-Score": "promis_pht"})
).drop(columns = "Raw Summed Score")

# Merge in the mental health scores
data = (data.merge(
  promis_global_mht, 
  left_on = "promis_global_ment",
  right_on = "Raw Summed Score",
  how = "left")
  .rename(columns={"T-Score": "promis_mht"})
).drop(columns = "Raw Summed Score")

del(prefixes, promis_7_map, promis_8_map, promis_10_map, 
    promis_num_cols, promis_set_1, promis_set_2, col, drop_cols)


# PASC ------------------------------------------------------------------------
# t1 and t5 get ps_pasc with symptom severity
# The responses change from T1 to T5 for the symptom questions. The responses
# in T5 resemble those in T2:T4
# T2:T4 get ps2_pasc with out symptom severity
# ps2_pasc subsets to those who answer yes or I don't know

# These are the 12 symptoms used to calculate a PASC score
# The responses between ps1 and ps2 are a bit different
# With ps2 pasc, we can assess PASC score in the past 3 months
# and in the past 30 days, whereas ps1 is currently.

pasc_symptoms = [
"sense",
"malaise",
"cough",
"think",
"thirst",
"heart",
"pain",
"fatigue",
"sex",
"faint",
"gastro",
"nerve"
]


for symp in pasc_symptoms:
  # Build a list of columns that contain the symptom as a first pass
  cols = [c for c in data.columns if c.startswith("ps_") and symp in c]

  # Build a temporary dataframe with all of the symptom columns
  df = data.select(cols)

  # Drop the burden, severity, and frequency columns
  drop_cols = [c for c in df.columns if any(s in c for s in ("burden", "sevdepaul", "freqdepaul"))]
  df = df.drop(columns=drop_cols)

  # Capture the names of the remaining columns
  cols_final = df.columns

  # Set the output variable name
  out_var = "ps_" + symp
  
  # Coalesce the remaining columns in the main data frame
  # .bfill() on a rowwise operation fills in from right to left
  data[out_var] = df[cols_final].bfill(axis=1).iloc[:, 0]


# Score t1 and t5 pasc --------------------------------------------------------
# Create a separate data frame subset to those that received the branching 
# questions.
# ps_ptpasc is a branching question. If Yes at T1 or T5, or Yes or IDK at T2-T4, 
# then the pasc is administered, otherwise it is not.

# Create a new data frame of just the identifiers and the pasc symptoms
pasc_data = data.loc[
  (data["ps_ptpasc"] == "Yes") | (data["ps_ptpasc_t5"]== "Yes") |
  (data["ps2_ptpasc"].isin(["Yes", "I don't know or prefer not to answer"])),
  ["record_id", "redcap_event_name"] + ["ps_" + s for s in pasc_symptoms]
]

# Score the pasc at t1 and t5. For T5, does not discriminate for whether the 
# symptom was experienced in the last 30 days or last 3 months at the moment

# These are the weights to multiply each binary symptom value
pasc_symptom_scores = [8, 7, 4, 3, 3, 2, 2, 1, 1, 1, 1, 1]

# row identifiers
pasc_ids = pasc_data.loc[
  pasc_data["redcap_event_name"].isin(["consent_and_t1_sur", "t5_survey"]),
  ["record_id", "redcap_event_name"]
]

# For each column, multiply by the corresponding weight
pasc_scores = pasc_data.loc[
  pasc_data["redcap_event_name"].isin(["consent_and_t1_sur", "t5_survey"]),
  ["ps_" + s for s in pasc_symptoms]
].apply(lambda col: col.str.contains("Yes", na=False).astype(int)) * pasc_symptom_scores

# Sum the scores rowwise
pasc_scores["pasc_score"] = pasc_scores.sum(axis=1)

# Create the pasc_positive variable
pasc_scores["pasc_positive"] = (pasc_scores["pasc_score"] >= 12).astype("int")

# Merge the pasc ids and scores back together
ps1 = pd.concat([pasc_ids, pasc_scores.loc[:, ["pasc_score", "pasc_positive"]]], axis = 1)


# Score the t2-t4 pasc instruments---------------------------------------------
pasc_ids = pasc_data.loc[
  ~pasc_data["redcap_event_name"].isin(["consent_and_t1_sur", "t5_survey"]),
  ["record_id", "redcap_event_name"]
]

# For each column, multiply by the corresponding weight
pasc_scores = pasc_data.loc[
  ~pasc_data["redcap_event_name"].isin(["consent_and_t1_sur", "t5_survey"]),
  ["ps_" + s for s in pasc_symptoms]
].apply(lambda col: col.str.contains("Yes", na=False).astype(int)) * pasc_symptom_scores

# Sum the scores
pasc_scores["pasc_score"] = pasc_scores.sum(axis=1)

# Create the pasc_positive variable
pasc_scores["pasc_positive"] = (pasc_scores["pasc_score"] >= 12).astype("int")

# Merge the pasc ids and scores back together
ps2 = pd.concat([pasc_ids, pasc_scores.loc[:, ["pasc_score", "pasc_positive"]]], axis = 1)


# Merge all of the pasc score back to the main data frame
data = data.merge(
  pd.concat([ps1, ps2], axis = 0), 
  on = ["record_id", "redcap_event_name"],
  how = "left")

# Clean the workspace
del(ps1, ps2, pasc_ids, pasc_scores, promis_global_mht, promis_global_pht)


# Remove the harmonized symptoms columns from the data set, but keep the 
# branching  *_ptpasc and symptom severity questions
data = (
  data
  .drop(
    columns = (
      data.loc[:, "ps_fatigue_t5":"ps_other_t5"]
      .columns
      .tolist())
  )
)

data = (
  data
  .drop(
    columns = (
      data.loc[:, "ps2_fatigue":"ps2_other"]
      .columns
      .tolist())
  )
)

# Harmonize the symptom severity items from t1 and t5-------------------------

# Create separate data frames of the section of columns containing the symtpom
# severity questions
ps_t1_sev_cols = (
  ["record_id", "timepoint"] + 
  data.loc[:, "ps_fatigue_burden":"ps_sex_burden"].columns.tolist()
  )

pasc_t1_severity = data.loc[
  data["timepoint"] == 1,
  ps_t1_sev_cols]

ps_t5_sev_cols = (
  ["record_id", "timepoint"] + 
  data.loc[:, "ps_fatigue_burden_t5":"ps_sex_burden_t5"].columns.tolist()
)

pasc_t5_severity = data.loc[
  data["timepoint"] == 5,
  ps_t5_sev_cols
]

# Visually inspect the columns names
inspect_cols = pd.DataFrame(
  {"t1_names": pasc_t1_severity.columns.tolist(),
  "t5_names": pasc_t5_severity.columns.tolist()
  }
)

cols_to_drop = (pasc_t1_severity.columns.tolist() +
  pasc_t5_severity.columns.tolist())

# Set a list of the columns to drop, excluding the id an timepoint
cols_to_drop = [s for s in cols_to_drop if s not in ("record_id", "timepoint")]


# Harmonize the t5 names to the t1 names
pasc_t5_severity.columns = pasc_t1_severity.columns.tolist()

data = data.drop(
  columns = cols_to_drop)

pasc_severity = pd.concat(
  [pasc_t1_severity, pasc_t5_severity], 
  axis=0
)

data = data.merge(
  pasc_severity,
  on = ["record_id", "timepoint"],
  how = "left"
)

del(pasc_t1_severity, pasc_t5_severity, cols, cols_final, cols_to_drop, drop_cols)


# Experiences of stigma -------------------------------------------------------
# This instrument is the lack of understanding subscale from the illness
# invalidation inventory.

# Only administered at t1 and t5 and is asked in reference to experienecs at
# PCCs and MDCs if a patient reports a visit in those site types within the
# past 3 months.

# Harmonize the names
# Place all values in one column for each item instead of 2
data.loc[
  :,
  ["pcc_appts", "pcc_appts_t5"]
].bfill(axis=1).iloc[:, 0]


stigma_vars = [
"pcc_appts",
"serious_pcc",
"consequences_pcc",
"mdc_appts",
"serious_mdc",
"consequences_mdc",
"talk_mdc"
]


for var in stigma_vars:
  # Build a list of columns that contain the symptom as a first pass
  cols = [c for c in data.columns if var in c]

  # Build a temporary dataframe with all of the symptom columns
  df = data.select(cols)

  # Capture the names of the remaining columns
  cols_final = df.columns
  
  # Coalesce the remaining columns in the main data frame
  # .bfill() on a rowwise operation fills in from right to left
  data[var] = df[cols_final].bfill(axis=1).iloc[:, 0]


# Remove the columns that are no longer needed
data = data.drop(
  columns = data.loc[
    :, 
    "pcc_appts_t5":"talk_mdc_t5"]
    .columns
)

# Convert NAs to Unknowns
cols = ["pcc_appts", "mdc_appts"]

data[cols] = data[cols].fillna("Unknown").astype("category")

# Calculate the LOU scores-----------------------------------------------------
# Set dictionary to be used for mapping the string values to numerical for 
# arithmetic operations. This is used for both PCC and MDC portions of the
# survey.
lou_labels = {
      "Never":1,
      "Rarely":2,
      "Sometimes":3, 
      "Often":4,
      "Very Often":5
}

# Score the PCC setting items -------------------------------------------------
# Capture the range of column names referencin LOU from PCC setting
lou_pcc_cols = (data.loc[:, "serious_pcc":"talk_pcc"]
  .columns
  .tolist()
)

# Create a separate data frame of the PCC LOU items
lou_pcc_df = data.loc[
  data["pcc_appts"] == "Yes", 
  ["record_id", "timepoint"] + lou_pcc_cols]

for col in lou_pcc_cols:
    lou_pcc_df[col] = lou_pcc_df[col].map(lou_labels)

# Count the number of NAs to determine which sum scores will be treated as NA
lou_pcc_df["na_counts"] = lou_pcc_df[lou_pcc_cols].isna().astype("int").sum(axis = 1)

# Calculate the LOU score
lou_pcc_df["lou_score_pcc"] = lou_pcc_df[lou_pcc_cols].mean(axis = 1)

# Change the values to na if the NA counts is greater than or equal to 2
lou_pcc_df.loc[
    lou_pcc_df["na_counts"] >= 2, "lou_score_pcc"
] = np.nan

# Set the final LOU PCC df
lou_pcc_df = lou_pcc_df.loc[:, ["record_id", "timepoint", "lou_score_pcc"]]

# Merge the score into the main data frame
data = data.merge(lou_pcc_df, on = ["record_id", "timepoint"], how = "left")

# Score the MDC setting items -------------------------------------------------

# Capture the range of column names referencin LOU from MDC setting
lou_mdc_cols = (data.loc[:, "serious_mdc":"talk_mdc"]
  .columns
  .tolist()
)

# Create a separate data frame of the MDC LOU items
lou_mdc_df = data.loc[
  data["mdc_appts"] == "Yes", 
  ["record_id", "timepoint"] + lou_mdc_cols]

for col in lou_mdc_cols:
    lou_mdc_df[col] = lou_mdc_df[col].map(lou_labels)

# Count the number of NAs to determine which sum scores will be treated as NA
lou_mdc_df["na_counts"] = lou_mdc_df[lou_mdc_cols].isna().astype("int").sum(axis = 1)

# Calculate the LOU score
lou_mdc_df["lou_score_mdc"] = lou_mdc_df[lou_mdc_cols].mean(axis = 1)

# Change the values to na if the NA counts is greater than or equal to 2
lou_mdc_df.loc[
    lou_mdc_df["na_counts"] >= 2, "lou_score_mdc"
] = np.nan

# Set the final LOU MDC df
lou_mdc_df = lou_mdc_df.loc[:, ["record_id", "timepoint", "lou_score_mdc"]]

# Merge the score into the main data frame
data = data.merge(lou_mdc_df, on = ["record_id", "timepoint"], how = "left")


# HRSN ------------------------------------------------------------------------
# Health Related Social Needs (HRSN) from American Community Health Survey
# Only administered at t1 and t5
hrsn_t1 = data.loc[
  data["timepoint"] == 1, 
  ["record_id", "timepoint"] + data.loc[:, "living_sit":"lonely"].columns.tolist()
]

hrsn_t5 = data.loc[
  data["timepoint"] == 5, 
  ["record_id", "timepoint"] + data.loc[:, "living_sit_t5":"lonely_change_t5"].columns.tolist()
]

# t5 has an additional set of questions that ask about change
hrsn_t5_change = hrsn_t5.loc[
  :, 

  ["record_id", "timepoint"] + 
  hrsn_t5.loc[:, hrsn_t5.columns.str.endswith("change_t5")].columns.tolist()
]

# Drop the columns that end in change_t5
hrsn_t5 = hrsn_t5.loc[:, ~hrsn_t5.columns.str.endswith("change_t5")]

# Drop the hrsn columns from since they will be merged back in, 16 variables for
# each
data = data.drop(columns = 
  data.loc[:, "living_sit":"lonely"].columns.tolist() +
  data.loc[:, "living_sit_t5":"lonely_change_t5"].columns.tolist()
 )

# Harmonize the names of the t1 and t5 hrsn columns to concatenate before
# merging
hrsn_t5.columns = hrsn_t1.columns.tolist()


# Merge the concatenated t1 and t5 data back to the main data frame, then merge
# the t5 change columns
data = (data
  .merge(
    (pd.concat([hrsn_t1, hrsn_t5], axis = 0)),
    on = ["record_id", "timepoint"],
    how = "left")
  .merge(
    hrsn_t5_change, 
    on = ["record_id", "timepoint"], 
    how = "left")
)

# Remove un-necessary data
# del(hrsn_t1, hrsn_t5, hrsn_t5_change)


# Recode the living probs columns from checked to binary
checked_cols = (
  data.loc[:, "living_probs___1":"living_probs___8"].columns.tolist()
)

data[checked_cols] = (
  data[checked_cols]
  .apply(lambda col: col.map({"Checked": 1}).fillna(0))
)

del(checked_cols)

# Set as ordered categorical for tabulation food_worry through food_last
levels = ["Never true", "Sometimes true", "Often true" ]

for col in ["food_worry", "food_last"]:
    data[col] = pd.Categorical(
        data[col],
        categories=levels,
        ordered=True,
    )

# Transportation
data["transport"] = pd.Categorical(
  data["transport"],
  categories = ["No", "Yes"],
  ordered = True
)

# Help today
data["help_daytoday"] = pd.Categorical(
  data["help_daytoday"],
  categories = ["I need a lot more help", "I could use a little more help", "I get all the help I need", "I don't need any help"],
  ordered = True
)

# Lonely
data["lonely"] = pd.Categorical(
  data["lonely"],
  categories = ["Always", "Often", "Sometimes", "Rarely", "Never"],
  ordered = True
)

# to prevent the fragmented data frame warning
data = data.copy() 

# Summary of needs by domain
# Create a subset to perform the scoring on.
hrsn_data = data.loc[
  data["timepoint"].isin([1, 5]), hrsn_t1.columns]

# Living Need
# Living need is the sum of living sit where responses other than having a
# steady place to live are asigned a 1, and the sum of living_probs___1:7.
# If the sum of these two variables is greater than 1, the a living need is
# indicated.
hrsn_data["living_sit"] = hrsn_data["living_sit"].isin([
  "I have a place to live today, but I am worried about losing it in the future",
  "I do not have a steady place to live (I am temporarily staying with others, in a hotel, in a shelter, living outside on the street, on a beach, in a car, abandoned building, bus or train station, or in a park)"
]).astype("int")

hrsn_data["living_prob_sum"] = hrsn_data.loc[:, "living_probs___1":"living_probs___7"].sum(axis=1)

hrsn_data["living_need"] = (hrsn_data["living_sit"] + hrsn_data["living_prob_sum"] > 0).astype("int")

# Food Need
hrsn_data["food_worry"] = hrsn_data["food_worry"].isin([
  "Often true",
  "Sometimes true"
]).astype("int")

# Food worry
hrsn_data["food_last"] = hrsn_data["food_last"].isin([
  "Often true",
  "Sometimes true"
]).astype("int")

hrsn_data["food_need"] = (hrsn_data["food_worry"] + hrsn_data["food_last"] > 0).astype("int")

# Transport need
hrsn_data["transport_need"] = (hrsn_data["transport"] == "Yes").astype("int")

# Utilities need
hrsn_data["utilities_need"] = hrsn_data["utilities"].isin([
  "Yes",
  "Already shut off"
]).astype("int")

# Financial strain need
hrsn_data["fin_strain_need"] = hrsn_data["fin_strain"].isin([
  "Very hard",
  "	Somewhat hard"
]).astype("int")


# Social need
cols = ["help_daytoday", "lonely"]

for c in cols:
  hrsn_data[c] = hrsn_data["help_daytoday"].isin([
  "I could use a little more help",
  "I need a lot more help"
]).astype("int")

hrsn_data["social_need"] = (hrsn_data["help_daytoday"] + hrsn_data["lonely"] > 0).astype("int")


# Select the dichotomous need columns and identifiers
hrsn_data = hrsn_data.loc[:, [
    "record_id",
    "timepoint",
    "living_need",
    "food_need",
    "transport_need",
    "utilities_need",
    "fin_strain_need",
    "social_need"
]]

# Calculate the summary score
hrsn_data["hrsn_need_score"] = hrsn_data.loc[:, "living_need":"social_need"].sum(axis=1)

# Merge the dichotomous need variables and summary score back int to the main data frame
data = data.merge(hrsn_data, on = ["record_id", "timepoint"], how = "left")


# Experiences with care -------------------------------------------------------
# Only adinistered at t2, t3, and t4 and they use the same instrument. No 
# column name harmonization needed.
# Apply categorical ordering
# data.loc[:, data.columns.str.endswith("_pcc")] # to view the column names

pcc_cols = data.loc[:, "explain_pcc":"medinfo_pcc"].columns.tolist()
mdc_cols = data.loc[:, "explain_mdc":"medinfo_mdc"].columns.tolist()
all_cols = pcc_cols + mdc_cols

levels = ["No", "Yes, somewhat", "Yes, definitely"]

for c in all_cols:
  data[c] = pd.Categorical(data[c], categories = levels, ordered = True)


# Disability ------------------------------------------------------------------
# Only administered at t2
data.loc[data["timepoint"] == 2,"disability"] = (
  data.loc[data["timepoint"] == 2, "disability"].fillna("Unknown")
)


# Filter out the enrollment management rows and columns ----------------------
# The enrollment management df contains all of the columns from the first two
# redcap events. It can be used to identify the columns to drop from the 
# longitudinal dataset. With the exception of list to avoid dropping 
# identifiers and other columns that should be maintained in the longitudinal
# data set. Errors can be ignored, since they arise from the enrollment 
# management df having columns that are not represented in the longitudinal
# data set such as t1_pasc_complete
data = data.drop(
    columns=enrollment.columns.drop(
      ["record_id", 
      "pcc_or_mdc", 
      "site_name", 
      "current_enroll_status"]),
    errors="ignore"
)

# Exclude the pre-enrollment and screening rows
data = data.loc[
  ~data["redcap_event_name"].isin(["patient_preenrollm", "screening_and_enro"]),
  :]

# Add and drop columns before output ------------------------------------------
# Merge in the consented and consent_date columns
data = data.merge(
  enrollment.loc[
  enrollment["record_id"].isin(data["record_id"]), 
  ["record_id", "consented", "consent_date"]],
  on = "record_id",
  how = "left"
)

# Drop consent_name since its an identifying value and redcap_survey_identifier
data = data.drop(columns = [
  "consent_name", 
  "redcap_survey_identifier"])


# Output to .csv --------------------------------------------------------------
# Create timestamp
timestamp = datetime.now().strftime("%Y-%m-%d")

# Define output directory
output_dir = Path("patient-pipeline/data/clean/survey")

# Save CSV
data.to_csv(
    output_dir / f"patient_survey_{timestamp}.csv",
    index=False
)

# Save to Parquet to preserve categorical/ordered variables
data.to_parquet(
  output_dir / f"patient_survey_{timestamp}.parquet", 
  engine="pyarrow", 
  index=False)