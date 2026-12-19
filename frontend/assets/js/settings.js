const photoInput = document.querySelector('.portrait input');
photoInput?.addEventListener('change', () => {
  const picture = document.querySelector('.portrait b');
  const file = photoInput.files[0];
  if (!file) return;
  const preview = new Image();
  preview.alt = '';
  preview.onload = () => {
    if (photoInput.files[0] === file) picture.replaceChildren(preview);
    URL.revokeObjectURL(preview.src);
  };
  preview.onerror = () => URL.revokeObjectURL(preview.src);
  preview.src = URL.createObjectURL(file);
});
