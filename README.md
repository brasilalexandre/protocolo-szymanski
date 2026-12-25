# Protocolo Szymanski

Checklist diário de fortalecimento, caminhada e recuperação. Feito em React, Vite e Tailwind CSS 3.

- Check-in de dor, que libera ou suspende a caminhada do dia.
- Cinco exercícios com imagem, instruções, registro de séries e cronômetro.
- O progresso fica salvo no próprio aparelho (`localStorage`) e recomeça zerado a cada dia.

## Uso

```bash
npm ci
npm run dev      # desenvolvimento
npm run lint
npm run build    # gera dist/
npm run preview  # confere o build
```

## Alterar os exercícios

Edite a lista `EXERCISES` em `src/App.jsx`. As imagens ficam em `public/`; prefira WebP com até 1600 px de largura.
