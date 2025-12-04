// Load saved theme on page load
document.addEventListener("DOMContentLoaded", () => {
    const savedTheme = localStorage.getItem("theme");

    if (savedTheme === "dark") {
        document.documentElement.classList.add("dark");
        document.getElementById("theme-toggle").textContent = "☀️";
    } else {
        document.documentElement.classList.remove("dark");
        document.getElementById("theme-toggle").textContent = "🌙";
    }
});

// Toggle theme on button click
document.addEventListener("click", (e) => {
    if (e.target.id === "theme-toggle") {
        const html = document.documentElement;
        const isDark = html.classList.toggle("dark");

        localStorage.setItem("theme", isDark ? "dark" : "light");

        e.target.textContent = isDark ? "☀️" : "🌙";
    }
});
