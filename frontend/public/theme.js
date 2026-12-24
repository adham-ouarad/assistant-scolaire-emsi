// Dark mode before the first paint (a separate file: the Content-Security-Policy forbids inline scripts)
if (localStorage.theme === 'dark' || (!('theme' in localStorage) && matchMedia('(prefers-color-scheme: dark)').matches))
  document.documentElement.classList.add('dark')
