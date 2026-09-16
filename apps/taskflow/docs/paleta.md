# Paleta TaskFlow

Identidade retrô com contraste **quente × frio**. Os oito tons abaixo são a fonte
da identidade; nenhuma matiz nova entra no sistema.

`#D92C1D` · `#F08B5A` · `#D7B299` · `#F1F1DB` · `#88C2C1` · `#53C0CE` · `#19819C` · `#5E4253`

## Mapeamento semântico

| Papel na interface | Tom da paleta | Token |
|---|---|---|
| Fundo da página / cartão | Creme `#F1F1DB` | `--tf-ground`, `--tf-surface` |
| Texto | Ameixa `#5E4253` | `--tf-ink` |
| Ação, marca, foco | Petróleo `#19819C` | `--tf-accent-fill` |
| Status *Em andamento* | Turquesa `#53C0CE` | — |
| Status *Em revisão* | Laranja salmão `#F08B5A` | `--tf-warn-fill` |
| Status *Concluída* | Verde-água `#88C2C1` | `--tf-ok-fill` |
| Status *Bloqueada* | Ameixa `#5E4253` | `--tf-blocked-fill` |
| Status *Não iniciada* | Bege rosado `#D7B299` | `--tf-neutral-soft` |
| **Prazo vencido / a vencer** | Vermelho `#D92C1D` | `--tf-danger-fill` |

**O vermelho é de urgência, não de status.** Ele é o único sinal que precisa
gritar na lista; gastá-lo num status o tornaria ruído.

## Convenção dos tokens

Três variantes por papel, porque um tom vibrante que funciona como preenchimento
raramente tem contraste suficiente como texto sobre creme:

| Sufixo | Uso | Exemplo |
|---|---|---|
| `--tf-<papel>` | **texto** — tom aprofundado, contraste garantido | `--tf-warn: #8F430F` |
| `--tf-<papel>-fill` | **preenchimento e borda** — o tom vivo da paleta | `--tf-warn-fill: #F08B5A` |
| `--tf-<papel>-soft` | **fundo de realce** — tinta clara da mesma matiz | `--tf-warn-soft: #FAE1CF` |

Salmão `#F08B5A` sobre creme rende cerca de 2:1 — ilegível como texto. O tom de
texto é o mesmo salmão aprofundado, não uma cor nova: a identidade se mantém e o
prazo continua legível no celular, sob sol.

## Tema escuro

Os papéis se invertem em vez de a paleta ser trocada: o **creme vira o texto** e a
**ameixa vira o fundo**. O contraste quente × frio da referência é preservado, e
os tons frios (turquesa, verde-água) ganham versões mais claras para segurar
contraste sobre ameixa escura.

## Onde isso vive

- **App real:** `frontend/src/index.css` declara `--tf-*` em `:root`, no
  `@media (prefers-color-scheme: dark)` e em `:root[data-theme='dark']`, e os
  expõe ao Tailwind via `@theme` — daí saem `bg-surface`, `text-danger`,
  `border-line`, `font-display`.
- **Protótipo:** `docs/prototipo-v1.html` repete os mesmos valores.

Ao construir telas novas (fases 1.3 em diante), **use os tokens, nunca um hex
literal** — um literal só funciona num dos dois temas.

## Tipografia

Archivo (títulos e rótulos), IBM Plex Sans (corpo), IBM Plex Mono (datas e
contadores — dígitos de largura fixa para as colunas alinharem).
