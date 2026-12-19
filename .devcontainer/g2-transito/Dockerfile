FROM mcr.microsoft.com/devcontainers/python:1-3.12-bookworm

# O repositório do Yarn que vem na imagem está com a chave GPG vencida e quebra o apt-get das features.
RUN grep -rl 'dl.yarnpkg.com' /etc/apt/sources.list.d/ | xargs -r rm -f
