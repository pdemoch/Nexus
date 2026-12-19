# Nexus
Extração local Gobi → Bronze. Configure .env a partir de .env.example com credenciais próprias. Execute `docker compose build worker` e depois `docker compose up -d --no-build`. Em instalação nova, abra [Extrações](http://127.0.0.1:5174) e clique em Iniciar carga. A agenda persiste entre reinícios. Mantenha o Docker em execução.

O [Grafana](http://127.0.0.1:3000/d/nexus-bronze) usa admin e GRAFANA_ADMIN_PASSWORD na primeira instalação. O Prometheus consulta a API internamente. A interface é local, sem autenticação de aplicativo. Não exponha as portas à rede.

Os volumes nexus_metadata e nexus_bronze guardam respectivamente o PostgreSQL e os arquivos JSON gzip. Faça backup de ambos com a extração parada. Não use down -v para reiniciar.

Execute `docker compose exec worker python -m unittest` para validar o calendário. Veja [especificação](NEXUS_SPEC.md).
