# Carrega apenas as configurações compartilhadas pelos scripts.
config_file="$(dirname -- "${BASH_SOURCE[0]}")/.env"
if [[ -f $config_file ]]; then
  while IFS= read -r line || [[ -n $line ]]; do
    if [[ $line =~ ^[[:space:]]*(export[[:space:]]+)?(BROKER_URI|BROKER_TENANT|AI_WEBHOOK_URI)[[:space:]]*=[[:space:]]*(.*)$ ]]; then
      key=${BASH_REMATCH[2]}
      value=${BASH_REMATCH[3]}
      value=${value%"${value##*[![:space:]]}"}
      case "$value" in
        \"*\") value=${value:1:-1} ;;
        \'*\') value=${value:1:-1} ;;
      esac
      if [[ -z ${!key-} ]]; then
        printf -v "$key" '%s' "$value"
      fi
    fi
  done < "$config_file"
fi
