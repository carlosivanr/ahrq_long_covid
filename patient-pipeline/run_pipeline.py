# Run from the repository root.
import logging

logging.basicConfig(
    filename="D:/ahrq_long_covid/patient-pipeline/logs/run_pipeline.log",
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
)

scripts = [
    "patient-pipeline/extract/deidentified_patient/extract_patient_deidentified.py",
    "patient-pipeline/extract/patient_survey/extract_patient_survey.py",
    "patient-pipeline/transform/enrollment_management.py",
    "patient-pipeline/transform/patient_survey.py",
]

logging.info("Pipeline started")
for script in scripts:
    logging.info("Running %s", script)
    exec(open(script, encoding="utf-8").read())
logging.info("Pipeline completed")
