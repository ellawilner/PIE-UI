const imageDialog = document.createElement("dialog");
imageDialog.className = "image-lightbox";
imageDialog.setAttribute("aria-label", "Expanded image");

const closeButton = document.createElement("button");
closeButton.type = "button";
closeButton.className = "image-lightbox-close";
closeButton.textContent = "Close";

const expandedImage = document.createElement("img");

imageDialog.append(closeButton, expandedImage);
document.body.append(imageDialog);

let previousScrollX = 0;
let previousScrollY = 0;

function openImage(image) {
  previousScrollX = window.scrollX;
  previousScrollY = window.scrollY;
  expandedImage.src = image.currentSrc || image.src;
  expandedImage.alt = image.alt;
  imageDialog.showModal();
  window.requestAnimationFrame(() => {
    window.scrollTo(previousScrollX, previousScrollY);
  });
}

document.querySelectorAll("section img:not([data-carousel-image])").forEach((image) => {
  image.tabIndex = 0;
  image.dataset.lightbox = "";
  image.setAttribute("role", "button");
  image.setAttribute("aria-haspopup", "dialog");
  image.setAttribute("aria-label", `Expand image: ${image.alt || "image"}`);

  image.addEventListener("click", () => openImage(image));
  image.addEventListener("keydown", (event) => {
    if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      openImage(image);
    }
  });
});

closeButton.addEventListener("click", () => imageDialog.close());
imageDialog.addEventListener("click", (event) => {
  if (event.target === imageDialog) {
    imageDialog.close();
  }
});
imageDialog.addEventListener("close", () => {
  expandedImage.removeAttribute("src");
  window.requestAnimationFrame(() => {
    window.scrollTo(previousScrollX, previousScrollY);
  });
});
