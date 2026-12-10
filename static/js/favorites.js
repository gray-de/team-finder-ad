document.addEventListener('DOMContentLoaded', () => {
  document.querySelectorAll('.project-fav-icon').forEach(button => {
    button.addEventListener('click', async event => {
      event.preventDefault();
      if (button.disabled) return;
      button.disabled = true;
      try {
        const response = await fetch(`/projects/${button.dataset.projectId}/toggle-favorite/`, {
          method: 'POST',
          headers: {'X-CSRFToken': window.getCookie('csrftoken')}
        });
        if (!response.ok) throw new Error('Не удалось обновить избранное');
        const data = await response.json();
        if (document.body.dataset.page === 'favorites' && !data.favorited) {
          window.location.reload();
          return;
        }
        button.classList.toggle('favorite', data.favorited);
        button.classList.toggle('not-favorite', !data.favorited);
        button.dataset.fav = String(data.favorited);
        button.title = data.favorited ? 'Удалить из избранного' : 'Добавить в избранное';
      } catch (error) {
        if (window.toast) window.toast(error.message, {type: 'error'});
      } finally {
        button.disabled = false;
      }
    });
  });
});
