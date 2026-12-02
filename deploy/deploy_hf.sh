#!/usr/bin/env bash
# Deploy AI Video Studio to a Hugging Face Space.
#   HF_TOKEN=hf_xxx ./deploy/deploy_hf.sh <hf-username>/<space-name>
# Creates the Space (Gradio SDK) if needed and pushes the app to it.
set -euo pipefail
SPACE="${1:?usage: deploy_hf.sh <user>/<space-name>}"
: "${HF_TOKEN:?set HF_TOKEN to a Hugging Face write token}"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
STAGE="$(mktemp -d)"
curl -sf -X POST https://huggingface.co/api/repos/create -H "Authorization: Bearer $HF_TOKEN" \
  -H "Content-Type: application/json" \
  -d "{\"type\":\"space\",\"name\":\"${SPACE#*/}\",\"sdk\":\"gradio\",\"private\":false}" >/dev/null \
  && echo "created Space $SPACE" || echo "Space $SPACE exists (or could not be created) – pushing anyway"
cd "$ROOT"
git ls-files -z | grep -zv '^deploy/' | xargs -0 -I{} cp --parents {} "$STAGE"/
mv "$STAGE/README.md" "$STAGE/DOCS.md"
cp deploy/huggingface/SPACE_README.md "$STAGE/README.md"
cp deploy/huggingface/packages.txt "$STAGE/packages.txt"
cd "$STAGE"
git init -q -b main
git add -A
git -c user.name="AI Video Studio" -c user.email="deploy@localhost" commit -qm "Deploy AI Video Studio"
git push -f "https://user:${HF_TOKEN}@huggingface.co/spaces/${SPACE}" main
echo "Deployed: https://huggingface.co/spaces/${SPACE}"
