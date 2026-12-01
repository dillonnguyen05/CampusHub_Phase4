// Open course and assignment cards when an overview link targets them.
function openLinkedCard() {
  const target = document.getElementById(window.location.hash.slice(1));
  if (target instanceof HTMLDetailsElement) {
    target.open = true;
    target.scrollIntoView({ block: "nearest" });
  }
}

window.addEventListener("hashchange", openLinkedCard);
openLinkedCard();
