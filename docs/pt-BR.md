# Galaxy S20 FE como servidor Linux ARM64

O alvo é o **SM-G780G/DS**, com Snapdragon 865, codinome `r8q` e produto
`r8qxx`. O proprietário confirmou a identificação da unidade ensaiada.
O [Debian 13.8 funciona no aparelho](physical-boot.md#unattended-server),
com systemd, raiz ext4 na UFS interna e acesso SSH pelo Wi-Fi e pelo
Tailscale. O servidor aceitou conexões na bateria com o cabo removido.
**Não grave no Galaxy os
arquivos gerados pelo laboratório.** O modelo de 5G e o S20 FE com Exynos
ficam fora do escopo.

O [procedimento de compilação para o firmware CVJ1](native-build.md)
separa a [porta de diagnóstico USB](native-usb.md) da [imagem Debian
nativa](native-debian.md). O ambiente inicial pode ser diagnosticado
antes de montar o armazenamento. A chave SSH do operador dá acesso
administrativo e deve ficar fora do Git. A conta dos agentes é separada.

## Uso do servidor

**No celular com Termius**, ligue o Tailscale e abra o host salvo
do S20 FE. Com o [hub instalado](console.md), uma nova conexão
interativa já mostra **Projetos**. Se estiver no prompt do S20,
digite `hub`. Escolha o número do projeto, pressione Enter e escolha
a ferramenta. **Terminal** abre a pasta do projeto como `agent`.
O ponto colorido identifica uma sessão que você pode retomar.

**Na tela do S20**, toque uma vez para acordar, digite o PIN de seis
dígitos e escolha um projeto. Use **Próxima** para ver a outra página.
No terminal, você pode ocultar o teclado, alternar entre 60 e 80 colunas
e consultar o histórico. **Voltar** mantém a sessão aberta. O cadeado
apaga a tela e bloqueia o acesso local. Após três minutos sem toque,
o bloqueio é automático. Para criar ou trocar o PIN, escolha `p` no
menu inicial do Termius ou execute `hub pin` no prompt do S20.

| O que fazer | Como acessar |
| --- | --- |
| Retomar a mesma sessão nos dois dispositivos | Abra o mesmo projeto e escolha a mesma ferramenta. |
| Voltar ao menu do Termius sem encerrar o processo | Pressione `Ctrl-b`, solte e pressione `d`. |
| Voltar ao prompt administrativo | Pressione `0` e Enter até sair do menu. |
| Listar os repositórios na memória do S20 | Rode `hub list` no S20. |
| Abrir o S20 pelo notebook | Com o [atalho opcional](console.md#workstation-shortcut), execute `s20`. |
| Entrar em uma conta Supabase | No menu inicial, escolha `s` e depois `1` ou `2`. Confirme no navegador e digite o código somente no terminal. |
| Definir a conta para um projeto | Dentro do menu do projeto, escolha `s` ou use `hub conta PROJETO 2` no prompt. A escolha vale para novas sessões. |
| Conferir cada conta sem alterar a preferência | No terminal do projeto, use `sb1 whoami` ou `sb2 whoami`. |

Se a sessão já estava aberta, digite `exit` no Bash quando puder encerrar
o trabalho e abra **Terminal** de novo para usar a nova conta. Os comandos
`sb1` e `sb2` também permitem escolher a conta em uma única chamada.
Os projetos sem preferência usam a primeira conta por padrão. A seleção
é local e não vincula bancos nem altera as variáveis do aplicativo.

### Primeira conexão e diagnóstico

Na primeira conexão, confira a impressão digital da chave do servidor
por um canal independente. Gere uma chave Ed25519 em cada cliente e
cadastre somente a parte pública. Com o Tailscale ligado, o nome do
servidor no MagicDNS é `r8q-debian`. O usuário SSH é `operator`. Essa
conta tem acesso administrativo via sudo. A senha e o login remoto de
root ficam bloqueados. Veja o [guia de operação](server.md).

No Termius, use o endereço `r8q-debian`, a porta `22`, o usuário
`operator` e a chave que você gerou no próprio cliente. Com o Tailscale
ativo, abra uma conexão nova. Saia do menu com `0` e rode
`r8q-status --ssh`. O campo `this_login` mostra a posição da chave na
lista do servidor, a partir de 1. Se o valor for `null`, confira a chave
selecionada e veja as [limitações do diagnóstico](server.md#check-the-key-behind-a-login).
O comando omite os endereços e as impressões digitais.

No notebook, um comando remoto também funciona com o menu instalado.

```sh
ssh operator@r8q-debian 'r8q-status --ssh'
ssh operator@r8q-debian 'r8q-status'
```

As sessões sobrevivem ao fechamento do SSH. Depois de
reiniciar o aparelho, o systemd cria uma sessão vazia. Salve o
trabalho e os pontos de retomada antes de reiniciar. A raiz não
tem criptografia e o bootloader está desbloqueado. Mantenha controle
físico do aparelho e limite os privilégios das contas.

Para autenticar as ferramentas, use a conta `agent` e siga o
[procedimento de login](server.md#optional-provider-logins-on-the-phone).
O aparelho tem sessões próprias do GitHub, do Codex, da Vercel e de
duas contas do Supabase.
Guarde os códigos de confirmação e os tokens fora de conversas e
repositórios. O campo `reboot_required` do `r8q-status` indica quando
o Debian sinalizou uma reinicialização pendente.

## O que já foi verificado

- Na unidade física, o painel DSI exibiu a tela de bloqueio e o toque
  permitiu abrir os projetos. O Termius em outro celular acessou o
  S20 diretamente pela rede privada. O [registro do teste](console.md#native-verification)
  separa as verificações no aparelho dos testes com entrada simulada.

- O kernel 4.19.325 com os drivers da placa iniciou primeiro um ambiente
  de resgate na RAM. A sessão SSH autenticada por USB confirmou oito CPUs,
  86 zonas térmicas e a geometria da UFS. A leitura de BOOT e VBMETA
  coincidiu com a compilação local. RECOVERY e DTBO mantiveram os hashes
  originais. O aparelho usou os quatro DTBs originais e a sobreposição 3.
- O Debian substituiu os dados Android em USERDATA. Foram lidos e
  conferidos os 5 GiB escritos antes da primeira montagem. Após o boot
  do Debian, a expansão online deixou o sistema de arquivos com 223 GiB.
  O telefone voltou a iniciar sem botões e manteve a chave do SSH.
  A conta dos agentes executou Node.js, Python e Git. O próprio
  aparelho criou e publicou [uma alteração testada](https://github.com/profwilll/galaxy-s20-fe-linux-arm64/commit/994c267981eae1ac2f14006f5f61f047fcfaa4c7).
  Uma sessão autenticada do Codex executou os quatro testes dessa mudança.
- Em outra janela do tmux, uma conexão SSH iniciou o processo e a
  conexão seguinte liberou os testes. No [commit testado](https://github.com/profwilll/galaxy-s20-fe-linux-arm64/commit/edaca550790aa28edf1d5cf1fd5eb36ba7b4e680),
  212 testes passaram no aparelho e dois exigiram ferramentas do ambiente
  de compilação. Nesse ambiente, os 214 passaram. Os oito testes do
  diagnóstico também passaram no sandbox de leitura do Codex no S20 FE.
- Durante [uma hora de observação](native-observation.md), as 61 conexões
  SSH pelo Tailscale funcionaram sem reiniciar o serviço de Wi-Fi.
  Depois, o S20 reiniciou pelo Debian e recuperou a rede, a sessão
  vazia do tmux e os logins já autorizados. O [teste de retomada](native-checkpoint.md)
  confirmou o mesmo commit Git e concluiu a tarefa em SQLite uma
  única vez.
- O rádio QCA6390 precisou de um servidor de nomes QRTR, uma segunda
  assinatura de notificações WLFW e da separação entre a tradução de
  endereços de memória e a aceleração de pacotes IPA. A tentativa de
  ativar IPA provocou falha do kernel. O resgate em RAM funcionou.
  **Não ative IPA nesta configuração.** Veja o [diagnóstico](native-debian.md#radio-bring-up).
- Após oito segundos de interrupção do Wi-Fi, a associação e o endereço
  IPv4 voltaram em 3,08 segundos. Depois de reiniciar pelo Tailscale,
  a rede local voltou com o mesmo endereço e o túnel aceitou uma nova
  sessão SSH. A política de energia e as sessões das contas permaneceram.
  O monitor registra temperatura, alimentação e memória a cada minuto.
- No Galaxy com Android 12 original, o ADB identificou a placa, o firmware,
  o armazenamento e os recursos disponíveis. A coleta de uma hora teve 61
  amostras válidas. Dez pings ao notebook voltaram pela rede Wi-Fi local.
- O aparelho executou um cálculo no Node, verificou e guardou o resultado
  com Python e SQLite e recuperou o arquivo pelo Git. Codex, Copilot, AI
  Memory, GitHub CLI, Vercel, Supabase e Tailscale informaram suas versões.
  Os executáveis temporários foram removidos. Nenhuma conta foi migrada.
- O proprietário acessou o Recovery original e o Download Mode pelos botões.
  O Android voltou dos dois modos com verificação verde, bootloader bloqueado
  e os mesmos mapas de partições. O Wi-Fi voltou a responder a dez pings.
  Nenhum arquivo foi enviado ao modo Download.
- Em 29/12/2026 o proprietário confirmou o [desbloqueio físico com
  restauração de fábrica](recovery.md#distinguish-permission-from-an-actual-unlock)
  no firmware original `G780GXXS3CVJ1` (ZTO). Ativar o seletor OEM
  deixou o aparelho bloqueado. Com o celular desligado e desconectado,
  foi preciso segurar os dois volumes antes de inserir o cabo USB. Na tela
  de aviso, o proprietário seguiu a indicação de toque longo para entrar
  em **Device unlock mode** e confirmou o apagamento. Após conectar o
  Wi-Fi e autorizar novamente o ADB, a leitura mudou para
  `0 / unlocked / orange`. As partições mantiveram os mesmos nomes e
  tamanhos. A tela confirmou o desbloqueio. Nenhum kernel novo foi
  necessário para essa operação.
- Após o desbloqueio, a [leitura física da tabela](physical.md) confirmou
  as 87 entradas do CSC original. O telefone voltou sozinho ao Android com
  Wi-Fi e depuração USB. O sufixo da tabela divergiu. O tamanho de
  USERDATA continua indefinido na tabela. Não houve gravação de imagens.
- A árvore de hardware do firmware ZTO reserva áreas de memória ausentes
  no mapa experimental do Linux 6.18.70. A combinação observada usa o
  primeiro DTB e a quarta sobreposição. Preserve o conjunto original.
- O Linux 6.18.70 compilado no notebook iniciou numa máquina virtual ARM64.
  Um teste controlado de falha recuperou o diagnóstico de pânico e a última
  mensagem do console após uma reinicialização virtual.
- O [kernel experimental](build.md#experimental-board-driver-build) inclui
  os drivers do relógio do PMIC, da comunicação interna da Qualcomm e
  do controle de banda do processador. A análise estática verificou 25
  associações entre dispositivos e drivers. O boot sem disco passou no
  QEMU. O hardware do Galaxy ainda precisa de ensaios específicos.
- No [teste UFS](research/ufs.md), o Linux detectou quatro unidades
  virtuais e sete partições sem montar os volumes. O emulador falhou
  na consulta do modo de energia e na atualização de horário do UFS.
  No Galaxy há duas unidades com a mesma capacidade. Nunca identifique
  uma partição a gravar apenas pelo tamanho ou pela letra do disco.
- O Debian 13 ARM64 com 196 pacotes passou pelo primeiro boot, um reinício
  e uma partida a frio na VM. O SSH aceitou a chave do operador e recusou
  root e uma chave estranha. O histórico Git, os registros e o progresso
  de uma tarefa sobreviveram. O laboratório também verificou comunicação
  serial e uma sessão SSH por uma rede USB inteiramente virtual. Antes de
  carregar o Debian, uma VM sem disco transmitiu dois diagnósticos por
  USB serial, com uma desconexão e uma reconexão entre as amostras.
  Com o Debian iniciado, a rede USB simulada recuperou o IP configurado
  e uma nova conexão SSH sem reiniciar os serviços.
- Uma instalação virtual guardou um projeto Git e um banco SQLite por SSH.
  Removido o disco de teste, outra VM recusou a antiga chave e a cópia
  truncada, recuperou os arquivos íntegros e retomou o cálculo. O teste
  usa dados fictícios. A recuperação de firmware Samsung continua pendente.
- Em dois [ensaios de uma hora](validation.md#one-hour-of-supervised-codex-tasks-under-arm64-emulation),
  o Codex concluiu 13 e 12 tarefas nas respectivas janelas de observação.
  A CLI executou uma ferramenta e leu um valor aleatório. O provedor
  local simulado conferiu o resultado. A integração com um modelo
  remoto e o uso prolongado no Galaxy permanecem pendentes.
- Em [duas execuções mais longas](validation.md#extended-supervised-agent-runs),
  o Codex ARM64 completou 219 tarefas em 16 horas e 164 tarefas em
  12 horas. O provedor de teste permaneceu local. As janelas se
  sobrepuseram em duas VMs independentes. Cada uma manteve o SSH,
  o progresso e o serviço supervisionado, passou na verificação do
  sistema de arquivos e preservou a imagem-base. As [medições por
  hora](measurements/README.md) incluem memória disponível, uso de CPU,
  duração das tarefas e progresso. O console registrou avisos de
  montagem e atraso de temporizador. A estabilidade no telefone com
  Linux nativo ainda precisa ser medida.
- Em outro [teste isolado](lab.md#recover-an-edited-git-project-before-marking-work-complete),
  o Codex executou um teste que falhava, alterou um script Python em
  um repositório descartável e obteve o resultado correto. A correção
  foi pré-definida pelo simulador. O serviço falhou de propósito depois
  do commit local e antes de registrar a conclusão. O processo seguinte
  reconheceu a revisão e concluiu a tarefa sem repeti-la. A revisão e o
  contador persistiram depois de desligar e iniciar a VM.
- O [supervisor](lab.md#recover-a-stalled-agent-and-bound-repeated-failures)
  reiniciou um processo travado e limitou outro serviço que falhava
  repetidamente. Ao encher um volume isolado de 1 MiB, o teste preservou
  o contador anterior e conseguiu atualizá-lo após liberar espaço.
- Os testes de [dependências nativas](validation.md#offline-node-bindings-and-python-api)
  usaram 15 pacotes npm e 27 pacotes Python, incluindo oito específicos
  para AArch64. A API de teste recuperou o resultado do SQLite após
  reiniciar. Os projetos e ambientes de produção ficaram no notebook.
- Duas instâncias ARM64 do Tailscale se comunicaram com um servidor de
  controle de teste. A sessão SSH pôde ser reaberta após reiniciar o
  daemon. Em outra VM, a estação voltou a se associar ao Wi-Fi simulado
  após queda do ponto de acesso. A tarefa prosseguiu durante a interrupção
  e o SSH voltou pelas rotas local e Tailscale, sem novo cadastro.
  O processo original do tmux recebeu e confirmou uma mensagem pela
  nova sessão SSH após a recuperação da conexão.
- As [árvores da LineageOS](research/lineage-dt.md) indicaram faixas de
  memória reservada que divergem do Linux principal. Ainda faltam os
  arquivos da versão exata do Galaxy para comparar a seleção feita no boot.
- A [análise dos sensores](research/lineage-dt.md#trace-charging-temperature-inputs)
  encontrou quatro entradas de temperatura associadas a três canais no
  PM8150L. A árvore Linux compilada omite esse componente. O driver
  Samsung estudado fornece tensões para conversão pela pilha da bateria.
  O Linux principal já converte esses canais em temperatura. Os sensores
  da CPU sozinhos não comprovam a proteção térmica da bateria.
- Os [resultados detalhados](validation.md) distinguem a simulação dos
  ensaios no aparelho. O celular só foi inicializado com software Samsung.

## Como reproduzir

Use Linux com Docker já autorizado, Bash, Make, compilador C, Python 3.11+,
Git, curl, xz, liblz4.so.1, GnuPG, gpgv e dirmngr. Estime 15 GiB livres para o laboratório
básico e 25 GiB incluindo os ensaios opcionais. Execute os alvos em
sequência no notebook.

```sh
git clone https://github.com/profwilll/galaxy-s20-fe-linux-arm64.git
cd galaxy-s20-fe-linux-arm64
make test
make builder
make test-builder lint
make verify-kernel
make kernel
make early
make pstore
make rootfs
make verify-artifacts
make vm
make vm-restore
# Perfil experimental separado para verificar as dependências da placa
make board-kernel
make board-early
make vm-handoff vm-bindings
# Diagnóstico de armazenamento e reinício apenas no emulador
make ufs-kernel vm-ufs
make timer-kernel vm-timer-reset
make vm-interrupt
# Ensaio opcional com um kernel separado para simular o barramento USB
make usb-kernel
make early-usb
make vm-usb
# Comparação das árvores de referência, incluindo duas revisões de placa
make downstream-history check-board
make board-ufs board-idle board-sensors
# Tailscale e perda do Wi-Fi em uma rede isolada
make vm-tailnet
make wifi-kernel
make vm-wifi
make vm-wifi-tailnet
make vm-wifi-clock
```

O alvo `pstore` provoca uma falha intencional **apenas em uma VM sem discos**.
Os detalhes estão nos guias de [compilação](build.md), [diagnóstico](diagnostics.md)
e [instalação do Debian virtual](lab.md). Os testes com os clientes de
desenvolvimento exigem também Node 22 e npm 10 no computador.
Após `make rootfs`, use `make vm-clients MINUTES=60` para acompanhar uma
hora de execução. Com o kernel de placa já compilado, use
`make vm-board-clients MINUTES=60`. Os alvos opcionais `make vm-workspace`,
`make vm-watchdog`, `make vm-native` e `make vm-python` usam cópias
descartáveis da mesma base.
O [guia de medição](lab.md#summarize-one-complete-observation)
explica como guardar o registro local e obter um resumo sem copiar sua saída
completa.

Para obter um relatório de leitura do celular, use uma versão recente do ADB
com apenas um aparelho USB autorizado. Guarde o resultado localmente.

```sh
umask 077
mkdir -p .local/device
python3 tools/phone.py probe >.local/device/before.json
```

Os testes adicionais em Android são opcionais. `python3 tools/wifi_test.py`
usa o Wi-Fi para alcançar o notebook local. `python3 tools/handset_test.py`
transfere temporariamente o verificador de memória. `make runtime-test` e
`make provider-test` transferem pacotes temporários maiores, cada um em uma
pasta própria, e exigem 2 GiB livres. Consulte [as condições de uso](build.md).
Nunca publique relatórios brutos, firmware, chaves ou dados da rede.

## Limites da instalação física

O Linux inicia o Debian diretamente. A experiência preservou o bootloader,
o recovery, a partição SUPER e os dados de calibração. Consulte o
[diagnóstico do rádio](native-debian.md#radio-bring-up). O carregamento
e a supervisão térmica precisam de acompanhamento prolongado.
O [porte comunitário de referência](https://github.com/sitsirK/r8q-arch)
foi preparado para a família 5G e altera partições. O caminho da
[LineageOS para a variante LTE](https://wiki.lineageos.org/devices/r8q/install/variant1/)
exige firmware Android 13. A unidade testada manteve a base CVJ1 do Android 12. Uma atualização
pode elevar a revisão mínima permitida para restauração.

Veja as [decisões de arquitetura](architecture.md). Antes de
alterar o aparelho, leia a [pesquisa técnica](research/kernel.md)
e o [roteiro de recuperação](recovery.md). Será necessário confirmar que
existe um conjunto de restauração assinado compatível, uma via de recuperação
e autorização explícita do proprietário para cada intervenção destrutiva.
O acesso aos menus de recuperação por si só não comprova a reinstalação.

O notebook continua responsável por compilação, diagnóstico, backups e
serviços que usam credenciais existentes. O [mapa de migração](hub.md)
descreve o que pode ser reimplantado gradualmente.
