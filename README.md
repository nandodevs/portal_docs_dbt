# Market Activity Pulse (Macro Calendário)

## Visão Geral
Este projeto dbt automatiza a geração e manutenção da tabela de dimensão `dim_market_calendar` na camada Gold do nosso Data Lake. O objetivo é fornecer uma fonte única de verdade para atributos de tempo, trimestres fiscais e sazonalidade, otimizando as análises de mercado da "Aura Analytics".

## Escopo de Dados
O pipeline dbt cobre o período histórico de **2017-06-01** até o final do mês atual (**2026-03-31** nesta execução), gerando um total de **2282** dias.

## Arquitetura de Pipeline

A linhagem de dados segue a arquitetura Medalhão:

* **Fonte:** Dados brutos de auditoria e configurações de calendário.
* **dbt Models (Silver):** Geração da série temporal e cálculos de atributos.
* **dim_market_calendar (Gold):** Tabela final formatada e validada.

(Visualize o diagrama de linhagem acima)

## Atributos Calculados
Este modelo fornece colunas detalhadas para análise, incluindo:

* **Datas:** Data atual formatada (DD/MM/YYYY), dias corridos.
* **Hierarquias de Tempo:** Ano, Mês, Dia, Dia da Semana, Semana do Ano, Trimestre.
* **Padrões de Mercado:** Sazonalidade (Estação Sul), Dia Útil/Fim de Semana.
* **Calendário Fiscal:** Ano Fiscal Inicial, Ano Fiscal Final, Ano-Trimestre Fiscal.

## Observabilidade e Qualidade
A saúde deste pipeline é monitorada pelo Elementary. Testes dbt de integridade e qualidade são executados diariamente para garantir:

* Unicidade e não-nulidade das chaves.
* Aderência às regras de negócios dos trimestres fiscais.
* Recência dos dados até o último dia do mês corrente.

Para detalhes visuais, acesse o relatório Elementary no Portal DataOps.
