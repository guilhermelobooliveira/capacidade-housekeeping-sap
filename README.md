# Capacidade e housekeeping SAP — demonstração offline

Projeto de portfólio em Python para explorar métricas **fictícias** de capacidade e crescimento a partir de CSV. A ferramenta compara o último snapshot com limiares configuráveis, calcula uma tendência linear descritiva quando existem observações em datas distintas e sugere pontos de revisão manual de housekeeping.

> **Escopo seguro:** execução somente local sobre o CSV informado. Não conecta ao SAP, não coleta métricas reais, não monitora em tempo real e não apaga, move ou altera arquivos. Os sistemas e valores do conjunto de exemplo foram inventados e não representam ambiente de cliente ou empregador.

## Requisitos

- Python 3.10 ou superior.
- Nenhuma dependência externa: execução e testes usam apenas a biblioteca padrão.

## Executar

Na raiz do projeto:

```bash
PYTHONPATH=src python3 -m capacidade_housekeeping data/snapshots_sinteticos.csv
```

Exemplo com parâmetros ajustados e saída JSON:

```bash
PYTHONPATH=src python3 -m capacidade_housekeeping data/snapshots_sinteticos.csv \
  --horizon-months 6 \
  --cpu-threshold 75 \
  --memory-threshold 82 \
  --disk-threshold 80 \
  --format json
```

A saída em texto é adequada para leitura no terminal; JSON pode ser redirecionado para arquivo se desejado. O programa não grava arquivos por conta própria.

### Opções

| Opção | Padrão | Significado |
|---|---:|---|
| `--horizon-months` | 12 | Horizonte da extrapolação linear, em meses; precisa ser maior que zero. |
| `--cpu-threshold` | 80% | Limiar de utilização p95 de CPU. |
| `--memory-threshold` | 80% | Limiar de utilização p95 de memória. |
| `--disk-threshold` | 85% | Limiar de disco utilizado sobre a capacidade. |
| `--format` | `text` | `text` ou `json`. |

Os limiares são parâmetros de demonstração, não recomendações universais nem substitutos de política operacional. A ferramenta informa se o valor observado já atingiu o limiar, se uma tendência positiva o alcançaria dentro do horizonte configurado ou se permanece abaixo dele.

## Formato do CSV

UTF-8 (com ou sem BOM), cabeçalho obrigatório e uma linha por snapshot de sistema:

| Coluna | Tipo/unidade | Interpretação |
|---|---|---|
| `date` | `AAAA-MM-DD` | Data da observação. |
| `system` | texto | Identificador do sistema; os dados de cada sistema são analisados separadamente. |
| `cpu_cores` | número > 0 | Capacidade total informada, em cores/vCPU. |
| `cpu_p95_pct` | 0–100 | Utilização p95 observada de CPU em porcentagem. |
| `memory_gb` | número > 0 | Capacidade total de memória em GB. |
| `memory_p95_pct` | 0–100 | Utilização p95 observada de memória em porcentagem. |
| `disk_gb` | número > 0 | Capacidade total de disco em GB. |
| `disk_used_gb` | número ≥ 0 | Espaço ocupado em disco, em GB, sem exceder a capacidade informada. |

O par sistema/data deve ser único. Capacidade e utilização de CPU/memória são convertidas em quantidade usada para calcular a tendência; para a comparação atual, a porcentagem observada é reportada. Disco usa `disk_used_gb / disk_gb`.

## Método e interpretação

- A análise usa todos os snapshots válidos disponíveis para o sistema, ordenados por data. A taxa é a inclinação de uma regressão linear simples sobre o tempo decorrido, expressa por mês médio (30,4375 dias).
- Com menos de duas datas distintas, a tendência e a projeção ficam explicitamente **indisponíveis** — nenhum histórico é presumido ou inventado.
- A projeção usa a inclinação observada e a capacidade do snapshot mais recente, mantida constante no cálculo. Ela é uma extrapolação matemática, não previsão garantida. Se houver aumento ou redução de capacidade ao longo do histórico, o modelo não atribui causa nem modela esse evento.
- Tendências não positivas não são tratadas como crescimento futuro até o limiar. Valores no horizonte e meses estimados são aproximações, sensíveis à sazonalidade, mudanças de arquitetura e qualidade/frequência dos dados.
- O status de limiar é um sinal simples e explicável. Não substitui alertas oficiais, baselines, dimensionamento, análise de causa-raiz ou validação da equipe responsável.
- A observação de housekeeping é somente uma pauta de revisão manual: conferir retenção aprovada, proprietário, criticidade, backup e janela com responsáveis. A saída não identifica um arquivo específico para remoção nem executa limpeza.

## Testes

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

Os testes cobrem leitura do CSV sintético, sinalização de tendência, ausência de projeção com uma observação, validação de limiar, duplicidade de snapshots e formato JSON da CLI.

## Estrutura

```text
src/capacidade_housekeeping/ código da análise e CLI
data/                        conjunto totalmente fictício para demonstração
tests/                       testes automatizados da biblioteca padrão
```

## Transparência

Projeto demonstrativo de portfólio, **criado com assistência de IA**. As premissas, limites, sinais e amostras sintéticas estão documentados acima; os resultados não devem ser usados para tomar decisões operacionais sem validação humana e dados autorizados.
