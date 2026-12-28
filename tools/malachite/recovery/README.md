# Malachite 6.12 — preparação para recuperação

**Proibido usar as imagens parciais do CI no aparelho.** O port ainda não iniciou no hardware. Esta ferramenta apenas coleta evidências. Não restaura imagens, não reinicia o telefone e não seleciona slots. Não é possível garantir recuperação sem perda de dados.

## Antes de conectar

1. Faça uma cópia independente dos dados importantes e confirme que consegue ler a cópia. Preserve acesso às contas e aos meios de autenticação. Imagens de sistema não recuperam arquivos pessoais criptografados.
2. Identifique a ROM instalada, versão, região, base de firmware e modificações de boot. Obtenha da fonte responsável pela ROM o pacote exato para voltar à instalação atual, com as instruções de recuperação e a soma publicada quando disponível. Não presuma que a ROM original de fábrica corresponde à instalação atual.
3. Não desbloqueie nem bloqueie novamente o bootloader para executar esta verificação. Não atualize o firmware, não desative AVB e não altere os slots. Se uma atualização estiver pendente ou em mesclagem, interrompa a preparação.
4. Use um PC pessoal confiável, cabo de dados estável e [Platform Tools oficiais](https://developer.android.com/tools/releases/platform-tools). Não compartilhe senhas, chaves de assinatura, número de série, IMEI ou acesso remoto ao PC.

## Consulta opcional por USB

Use Python 3.9 ou mais recente. Revise [preflight.py](preflight.py) antes de executar. O modo USB usa somente um dispositivo físico com Android já iniciado e depuração USB previamente autorizada. Não precisa de root. Não instale aplicativos no telefone. Se a autorização não for possível, pare. Ao terminar, desconecte e revogue a autorização da depuração que tiver concedido para este teste.

Execute no diretório que contém o script. Ajuste apenas o caminho para o executável confiável. No Windows use, por exemplo,

```powershell
py -3 .\preflight.py --adb C:\Android\platform-tools\adb.exe
```

No Linux ou macOS, se o SDK estiver instalado em Android/Sdk, use

```sh
python3 preflight.py --adb "$HOME/Android/Sdk/platform-tools/adb"
```

O resultado aparece no terminal. Campos nulos podem indicar restrições do Android. Não tente contornar essas restrições. Guarde o relatório localmente e revise antes de compartilhar. Nenhum relatório deve entrar no repositório.

A identificação do sistema pode vir de uma ROM doadora. Confira separadamente vendor, ODM, imagem de boot e plataforma. Se houver divergências, não deduza o modelo pela identificação da ROM doadora. Quando disponíveis, os campos ro.malachite.source mostram apenas a revisão do código, sem endereços de repositórios.

## Inspeção opcional de ZIP A/B no Windows

Execute com o telefone desconectado. Informe a soma SHA-256 publicada de forma independente pelo responsável pela ROM. O exemplo usa a variável de ambiente SHA256_ROM que deve conter os 64 dígitos hexadecimais. Sem a soma, omita a opção --sha256 e considere a origem não verificada.

```powershell
py -3 .\preflight.py --ota C:\Android\malachite\rom.zip --sha256 $env:SHA256_ROM
```

O script lê o ZIP sem extrair nem executar conteúdo. Compara pre-device, tipo A/B e os hashes internos do payload e dos metadados. Rejeita condições de versão de origem, downgrade ou limpeza sinalizadas nos metadados. Isso não valida a assinatura, nem prova que a atualização é completa ou serve para recuperação. Compare manualmente o identificador da versão com a instalação atual. Um port pode usar outro identificador. Não force a instalação em caso de divergência.

## Verificação de imagens no PC, com o telefone desconectado

Use somente imagens extraídas em uma pasta local de uma fonte confiável. Aponte o segundo comando para a pasta que contém os arquivos .img, não para um arquivo ZIP, para o telefone ou para um dispositivo de bloco.

```powershell
py -3 .\preflight.py --images C:\Android\malachite\images
```

```sh
python3 preflight.py --images "$HOME/malachite/images"
```

O script procura boot, init_boot, vendor_boot, dtbo, vbmeta, vbmeta_system e vbmeta_vendor. Procura também super ou oito imagens lógicas. Verifica alguns campos de cabeçalho e calcula SHA-256 para comparação independente. Imagens divididas ou outros layouts exigem revisão separada. Uma imagem super ou sparse com cabeçalho legível não comprova a presença das partições internas. A ferramenta não valida assinaturas, chaves, índices de reversão, versão da ROM ou compatibilidade com o aparelho.

Código de saída 0 indica apenas que as verificações limitadas daquele modo terminaram sem alertas. O código 1 pede revisão e 2 indica erro de execução. Os campos flash_allowed e recovery_verified permanecem falsos em todos os casos. A indicação de bloqueio é informativa e nunca é uma recomendação para desbloquear.

## Condições para interromper e plano de retorno

* Não iniciar o teste sem comprovar o caminho de recuperação específico da ROM e do modelo, incluindo acesso ao modo de recuperação ou bootloader sem depender do Android iniciado e reconhecimento pelo PC. Testar primeiro esse caminho sem gravar nada, em uma etapa acompanhada.
* Conferir o conjunto de imagens e a cadeia de verificação. Exigir compatibilidade entre kernel, ramdisks, árvore da placa e módulos. Uma imagem de boot isolada não comprova compatibilidade. O suporte a inicialização temporária neste modelo não foi confirmado.
* Não tratar o segundo slot como backup. Em [Virtual A/B](https://source.android.com/docs/core/ota/virtual_ab), partições dinâmicas podem usar snapshots. A recuperação automática de uma OTA não está garantida para alterações manuais.
* Se uma tentativa futura falhar, interromper tentativas repetidas, preservar a mensagem de erro e identificar o modo ainda acessível. Não formatar, não trocar slots às cegas, não bloquear novamente o bootloader e não usar opções de limpeza automática. Usar apenas a rota de restauração previamente verificada para aquela ROM. Se o PC não reconhecer nenhum modo, interromper e buscar assistência técnica.
* [Bloqueio e desbloqueio no Android](https://source.android.com/docs/core/architecture/bootloader/locking_unlocking) podem apagar dados. Manter o estado original durante toda a coleta.
