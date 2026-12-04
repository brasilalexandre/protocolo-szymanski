# Monitor diário de publicações

Baixa o caderno do dia pela API oficial (`GET /api/v1/caderno/{tribunal}/{data}/{meio}`), faz uma única busca local
por regex (clientes, advogado/OAB, teses) e grava `relatorios/AAAA-MM-DD.md`. Só biblioteca padrão do Python 3.

    cp config.exemplo.json config.json   # preencha tribunal, clientes, OAB, teses
    python3 diario_monitor.py             # caderno de ontem (--data AAAA-MM-DD ou --hoje)
    python3 -I tests/test_diario_monitor.py

Agendar (máquina com IP brasileiro; a API bloqueia o exterior), todo dia às 7h:

    0 7 * * * cd /caminho/monitor && python3 diario_monitor.py >> log.txt 2>&1

PDF no caderno exige `pdftotext` (poppler-utils).
