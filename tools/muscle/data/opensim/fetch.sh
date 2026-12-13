#!/usr/bin/env bash
# Download the OpenSim models used as an attachment reference, pinned to the commit recorded in
# ../opensim_notes.md. They are kept out of git; see the licence notes there before shipping anything derived.
set -euo pipefail
cd "$(dirname "$0")"
RAW=https://raw.githubusercontent.com/opensim-org/opensim-models/d9b05d470b1a481c222372c85b75772faf8f7792/Models
curl -fsSLO "$RAW/Rajagopal/Rajagopal2016.osim"
curl -fsSLO "$RAW/Rajagopal/RajagopalLaiUhlrich2023.osim"
curl -fsSLO "$RAW/Arm26/arm26.osim"
# Hamner 2010: licence unknown, internal cross-check only (not used for anything that ships)
curl -fsSLO "$RAW/Hamner/FullBodyModel_Hamner2010_v2_0.osim"
sha256sum *.osim
