#!/usr/bin/env bash
# leafmod: instalacja w WSL. Rozpakuj paczkę gdziekolwiek i uruchom:  bash instaluj.sh  (Leaf ZE1: bash instaluj.sh --ze1)
# Kopiuje narzędzie do ~/leaf/leafmod, dodaje polecenie "leafmod" i uruchamia "leafmod setup".
set -euo pipefail
D=$(cd "$(dirname "$0")" && pwd)
mkdir -p ~/leaf ~/.local/bin
if [ "$D" != "$HOME/leaf/leafmod" ]; then
  rm -rf ~/leaf/leafmod.nowy
  cp -r "$D" ~/leaf/leafmod.nowy
  rm -rf ~/leaf/leafmod
  mv ~/leaf/leafmod.nowy ~/leaf/leafmod
fi
cat > ~/.local/bin/leafmod <<'E'
#!/usr/bin/env bash
export PATH="$HOME/.local/bin:$PATH"
exec python3 "$HOME/leaf/leafmod/leafmod.py" "$@"
E
sed 's/leafmod.py"/leafmod.py" --ze1/' ~/.local/bin/leafmod > ~/.local/bin/leafmod-ze1      # Leaf ZE1 (2018+)
chmod +x ~/.local/bin/leafmod ~/.local/bin/leafmod-ze1
grep -q 'HOME/.local/bin' ~/.bashrc 2>/dev/null || echo 'export PATH="$HOME/.local/bin:$PATH"' >> ~/.bashrc
export PATH="$HOME/.local/bin:$PATH"
echo "zainstalowane: ~/leaf/leafmod, polecenia: leafmod (Leaf ZE0), leafmod-ze1 (Leaf ZE1)"
case "${1:-}" in
  --bez-setup) ;;
  --ze1) leafmod-ze1 setup ;;
  *) leafmod setup ;;
esac
