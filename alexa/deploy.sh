#!/usr/bin/env bash
# Mnemosyneum Alexa Skill deployment (ADR-0046, Sprint 013).
#
# This script is NOT run by mnemo and NOT run automatically by anything
# in this repository -- it requires real AWS and Amazon Developer
# credentials that do not exist in the Mnemosyneum server environment
# (no browser, no way to complete an interactive OAuth login). Run it
# yourself, from a machine where you can log into both the AWS CLI
# (`aws configure`) and the ASK CLI (`ask configure`).
#
# Every REQUIRED value below must be filled in before this script will
# work -- none of them can be discovered or generated automatically.
# See docs/architecture/ALEXA-DEPLOYMENT.md for exactly what each one
# is and where to get it.
set -euo pipefail

# ============================================================
# REQUIRED VALUES -- fill these in before running this script
# ============================================================
AWS_REGION="eu-central-1"                  # REQUIRED: your AWS region
LAMBDA_FUNCTION_NAME="mnemosyneum-alexa-skill"
IAM_ROLE_NAME="mnemosyneum-alexa-lambda-role"
HA_BASE_URL=""                              # REQUIRED: e.g. https://xxxxx.ui.nabu.casa (Nabu Casa) or your own HTTPS address for Home Assistant
HA_LONG_LIVED_TOKEN=""                      # REQUIRED: create under Home Assistant -> Profile -> Security -> Long-Lived Access Tokens
# ============================================================

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

if [ -z "$HA_BASE_URL" ] || [ -z "$HA_LONG_LIVED_TOKEN" ]; then
  echo "FEHLER: HA_BASE_URL und/oder HA_LONG_LIVED_TOKEN sind nicht gesetzt." >&2
  echo "        Diese Datei bearbeiten und die REQUIRED-Werte oben eintragen," >&2
  echo "        siehe docs/architecture/ALEXA-DEPLOYMENT.md." >&2
  exit 1
fi

echo "== 1/4: IAM-Rolle fuer die Lambda-Funktion =="
if ! aws iam get-role --role-name "$IAM_ROLE_NAME" >/dev/null 2>&1; then
  aws iam create-role \
    --role-name "$IAM_ROLE_NAME" \
    --assume-role-policy-document "file://$SCRIPT_DIR/iam-trust-policy.json"
  aws iam put-role-policy \
    --role-name "$IAM_ROLE_NAME" \
    --policy-name "mnemosyneum-alexa-logs" \
    --policy-document "file://$SCRIPT_DIR/iam-execution-policy.json"
  echo "Rolle erstellt -- kurze Pause, damit IAM sie propagiert."
  sleep 10
else
  echo "Rolle existiert bereits, ueberspringe."
fi
ROLE_ARN="$(aws iam get-role --role-name "$IAM_ROLE_NAME" --query 'Role.Arn' --output text)"
echo "Role ARN: $ROLE_ARN"

echo ""
echo "== 2/4: Lambda-Funktion packen und deployen =="
cd "$SCRIPT_DIR/lambda"
zip -q -r /tmp/mnemosyneum-alexa-lambda.zip lambda_function.py
if aws lambda get-function --function-name "$LAMBDA_FUNCTION_NAME" --region "$AWS_REGION" >/dev/null 2>&1; then
  aws lambda update-function-code \
    --function-name "$LAMBDA_FUNCTION_NAME" \
    --zip-file fileb:///tmp/mnemosyneum-alexa-lambda.zip \
    --region "$AWS_REGION"
else
  aws lambda create-function \
    --function-name "$LAMBDA_FUNCTION_NAME" \
    --runtime python3.12 \
    --role "$ROLE_ARN" \
    --handler lambda_function.lambda_handler \
    --timeout 10 \
    --zip-file fileb:///tmp/mnemosyneum-alexa-lambda.zip \
    --region "$AWS_REGION"
fi

echo ""
echo "== 3/4: Umgebungsvariablen setzen =="
aws lambda update-function-configuration \
  --function-name "$LAMBDA_FUNCTION_NAME" \
  --region "$AWS_REGION" \
  --environment "Variables={HA_BASE_URL=$HA_BASE_URL,HA_LONG_LIVED_TOKEN=$HA_LONG_LIVED_TOKEN}"

LAMBDA_ARN="$(aws lambda get-function --function-name "$LAMBDA_FUNCTION_NAME" --region "$AWS_REGION" --query 'Configuration.FunctionArn' --output text)"
echo "Lambda ARN: $LAMBDA_ARN"

echo ""
echo "== 4/4: Alexa Skill deployen (ask-cli) =="
echo "Voraussetzung: 'ask configure' wurde bereits einmal ausgefuehrt (Amazon-Entwickler-Login)."
cd "$SCRIPT_DIR"
if [ ! -f ".ask/ask-states.json" ]; then
  echo "Noch keine Skill-ID vorhanden -- initialisiere ein neues Skill-Projekt."
  echo "WICHTIG: Wenn ask-cli nach der Lambda-ARN fragt, folgende einfuegen:"
  echo "  $LAMBDA_ARN"
  ask deploy
else
  ask deploy
fi

echo ""
echo "Fertig. Teste die Skill im Alexa Developer Console Test-Tab, oder auf"
echo "einem echten Alexa-Geraet, das mit demselben Amazon-Konto verknuepft ist"
echo "(Test-Distribution 'PRIVATE' -- siehe skill-package/skill.json)."
