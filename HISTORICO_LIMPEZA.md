# Limpeza do histórico do Git (git filter-repo)

Como a pasta Documentos do Projeto/ e referências à empresa TechCorp/Chammas já estavam commitados, apagar os arquivos NÃO remove do histórico.

Opções recomendadas:

## Opção 1: git filter-repo (recomendado)
1. Instale git-filter-repo: pip install git-filter-repo ou https://github.com/newren/git-filter-repo
2. Crie cópia do repo (já temos gestao-de-perifericos-limpo)
3. Dentro da pasta .git original, rode:
   git filter-repo --path "Documentos do Projeto" --invert-paths --force (ou remove caminho)
   OU remova caminhos sensíveis: --path Documentos\ do\ Projeto/
   Também pode limpar nomes: mas arquivos são o foco

## Opção 2: BFG Repo-Cleaner (fácil)
https://rtyley.github.io/bfg-repo-cleaner/
java -jar bfg.jar --delete-folders "Documentos do Projeto" repo.git

## Opção 3: Criar repositório novo (mais simples)
1. Crie novo repo no GitHub (público ou privado primeiro, limpo)
2. Copie gestao-de-perifericos-limpo sem .git antigo
3. git init && git add . && git commit -m "init: projeto limpo" 
4. git branch -M main && git remote add origin <nova-url> && git push -u origin main

**Recomendado:** Opção 3. É mais seguro e sem risco.

Após isso, TROQUE senhas/app passwords que foram usadas (rotações).
