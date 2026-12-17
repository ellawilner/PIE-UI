const photos = [
  "final_photos/01afb032-7636-4f58-84b5-7d71ca67578b.JPG",
  "final_photos/189a35d3-fafc-4b64-b65e-5c49fab628d1.JPG",
  "final_photos/2beb59b9-10fa-4e5b-abb9-eec6b846f78a.JPG",
  "final_photos/31b46bf5-e38e-402f-a656-89b86a864f21.JPG",
  "final_photos/364691c2-4591-4ae8-aa7d-acda4e6e54c3.JPG",
  "final_photos/5bb6b7d9-d528-4bb7-b11b-f190905ee0e3.JPG",
  "final_photos/6701974a-74fc-44f2-88a1-87bb5f5047ec.JPG",
  "final_photos/82fcf0f7-3ee9-4822-8f31-1e7e5e4d65aa.JPG",
  "final_photos/b3e59e0b-b5da-4df7-9720-7da1086cabdc.JPG",
  "final_photos/b5355545-fb80-4f41-b17f-0813ed1beede.JPG",
  "final_photos/bddfb6ba-523e-4068-8d9a-8299d196c52f.JPG",
  "final_photos/c7b63182-420d-4cce-b044-b810c44557c2.JPG",
  "final_photos/dd7c9acd-ec0d-4701-a979-e308099345af.JPG",
];

const carousel = document.querySelector("[data-product-carousel]");
if (!(carousel instanceof HTMLElement)) {
  throw new Error("Final product carousel markup is missing.");
}

const image = carousel.querySelector("[data-carousel-image]");
const previousButton = carousel.querySelector("[data-carousel-prev]");
const nextButton = carousel.querySelector("[data-carousel-next]");

if (
  !(image instanceof HTMLImageElement) ||
  !(previousButton instanceof HTMLButtonElement) ||
  !(nextButton instanceof HTMLButtonElement)
) {
  throw new Error("Final product carousel arrows are missing.");
}

let currentIndex = 0;
let requestId = 0;

function showPhoto(index) {
  currentIndex = (index + photos.length) % photos.length;
  const requestedIndex = currentIndex;
  const currentRequestId = ++requestId;
  const nextPhoto = new Image();

  nextPhoto.onload = () => {
    if (currentRequestId !== requestId) {
      return;
    }

    image.classList.add("is-changing");
    window.setTimeout(() => {
      if (currentRequestId !== requestId) {
        return;
      }

      image.src = photos[requestedIndex];
      image.alt = `Sticker-Cutter final product photo ${requestedIndex + 1} of ${photos.length}`;
      image.classList.remove("is-changing");
    }, 100);
  };

  nextPhoto.onerror = () => {
    if (currentRequestId === requestId) {
      console.error(`Unable to load final product photo: ${nextPhoto.src}`);
      image.classList.remove("is-changing");
    }
  };

  nextPhoto.src = photos[currentIndex];
}

previousButton.addEventListener("click", () => {
  showPhoto(currentIndex - 1);
});

nextButton.addEventListener("click", () => {
  showPhoto(currentIndex + 1);
});
