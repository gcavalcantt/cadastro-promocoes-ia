# Plano da solução: cadastro de promoções

**1. Qual é o problema?**
Toda semana o time comercial envia uma planilha com promoções, e uma pessoa digita linha por linha no sistema da empresa. Isso leva horas e abre espaço para erro de preço. Na planilha de teste, de 150 linhas, havia produtos que não existem, lojas fechadas, datas trocadas, promoções repetidas e preços abaixo do custo, como um papel higiênico de R$ 16,01 anunciado por R$ 1,71.

**2. Quem é afetado?**
O time comercial, que envia a planilha e espera a promoção valer na loja. Quem digita as promoções hoje. Quem aprova preços. E a empresa, que perde dinheiro quando uma promoção errada chega à loja.

**3. Qual é a solução?**
Um sistema que recebe a planilha pela tela ou por e-mail e confere cada linha antes de cadastrar. As linhas corretas são cadastradas sozinhas. As arriscadas, como desconto alto, venda abaixo do custo ou dado ambíguo, ficam esperando um aprovador decidir. As impossíveis, como uma loja que não existe, voltam para o comercial com o motivo. A inteligência artificial ajuda em dois pontos: sugere o produto certo quando o código não bate com o nome, e explica cada caso em palavras simples. Ela nunca decide nada sozinha. Quem envia a planilha por e-mail recebe a resposta com o resultado em menos de um minuto.

**4. Como saberemos que funcionou?**
- **Horas economizadas por semana.** Na planilha de teste: cerca de 6 horas a menos por planilha. Digitar e conferir 150 linhas leva umas 7h30 (3 minutos cada); com o sistema, sobra decidir 41 casos (2 minutos cada). Esses tempos precisam ser medidos no dia a dia real.
- **Promoções com preço errado na loja.** A meta é zero. Toda promoção cadastrada pode ser rastreada até a linha da planilha e até quem aprovou.

**5. Quais são os riscos?**
- *Cadastrar um preço errado.* Preço abaixo do custo ou desconto acima de 30% nunca entram sozinhos: vão para aprovação.
- *O aprovador olhar só um dos problemas da linha.* Na planilha havia uma linha com data trocada **e** preço abaixo do custo. Mitigação para a próxima versão: pedir confirmação específica quando houver venda abaixo do custo.
- *Uma planilha inteira errada.* O lote pode ser desfeito de uma vez, sem apagar o histórico.
- *A inteligência artificial errar.* Ela só sugere; a tela mostra, ao lado, o preço e o custo de cada opção, para o aprovador conferir.
- *Planilha enviada duas vezes.* O sistema percebe o que já foi cadastrado e não repete.

**6. O que fica de fora da primeira versão?**
- Editar uma promoção já cadastrada: hoje se desfaz o lote e se envia a planilha corrigida. Fica mais simples e mais seguro.
- Planilha em Excel (.xlsx): só aceitamos CSV, que é o formato combinado.
- Ligação direta com o sistema real da empresa: o teste usa uma tabela que representa o sistema. A ligação real é o primeiro passo da prova de conceito.
- Avisos por WhatsApp e acesso por celular otimizado.

---

## Respostas da tarefa 5

**(a) O que a solução nunca deve fazer sozinha?**
Cadastrar preço abaixo do custo, desconto acima do limite, promoção que se sobrepõe a outra já ativa ou com duração fora do normal. Corrigir um dado por conta própria, como trocar datas invertidas ou escolher o código de um produto: ela pode **sugerir**, mas quem aplica é o aprovador. Tomar qualquer decisão com base na inteligência artificial. Apagar dados: desfazer um lote desativa as promoções e mantém tudo registrado.

**(b) Como você sabe que ela cadastrou certo?**
Por quatro caminhos que se complementam:
1. **Antes de gravar**, cada linha passa pelas regras. As 150 linhas da planilha de teste resultam em 76 cadastradas, 41 em aprovação e 33 rejeitadas. Esse resultado bate com a análise feita à parte, linha a linha.
2. **Na gravação**, o próprio banco recusa o que não pode existir, como duas promoções ativas do mesmo produto e loja no mesmo período. Isso valeu inclusive quando um aprovador tentou aprovar as duas.
3. **Nos testes**, 21 casos de negócio, um para cada tipo de problema, têm resultado esperado e acertam 100%. Ao todo são 85 testes automáticos rodando a cada mudança.
4. **Depois**, cada promoção leva à linha original da planilha, ao lote, a quem enviou e a quem aprovou. O painel mostra de onde vem cada número. Na ligação com o sistema real, o passo final é ler de volta o que foi gravado e comparar.
