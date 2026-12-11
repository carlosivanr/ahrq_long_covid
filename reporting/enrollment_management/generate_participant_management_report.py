# /////////////////////////////////////////////////////////////////////////////
# Carlos Rodriguez PhD, CU Anschutz, Department of Family Medicine
# 
# Generate participant management report
# This script is a driver program that will generate a report and place it in
# the ./reports directory.
#
# This script is designed to run on a weekly basis through Task Scheduler.
# /////////////////////////////////////////////////////////////////////////////

import os
import shutil
from datetime import date

import quarto
# from pyprojroot import here


# Set todays date in yyy-mm-dd for appending to file names
today = date.today().strftime("%Y-%m-%d")

# Set the project root directory for concatenating file paths
project_root = "D:\\ahrq_long_covid"

# Change the current working directory
os.chdir(".\\reporting\\enrollment_management")

# Set the path root for the .qmd file for concatenating file names
qmd_path_root = project_root + "\\reporting\\enrollment_management"

# Set the input file name
qmd_file = qmd_path_root + "\\participant_management_qa.qmd"

# Set the output file name
html_file = "participant_management_" + today + ".html"

# Set the output directory
output_dir = qmd_path_root + "\\reports"

# Render the report, this will output the file the project root directory
# When running interactively this will output to the root directory, but it looks off
# When running interactively in the qmd_path_root, it works fine
quarto.render(
  input = qmd_file,
  output_file = html_file,
  )

# Move the file from the project root directory to the output directory
source = qmd_path_root + "\\" + html_file
shutil.move(source, output_dir)