import { Link } from "react-router-dom";
import SiteFooter from "../components/SiteFooter.jsx";
import StayHeaderLogo from "../components/StayHeaderLogo.jsx";
import usePageTitle from "../utils/usePageTitle.js";

const AUSTIN_FOUND_PET = "https://www.austintexas.gov/animal-services/found-pet";
const HUMANE_WORLD = "https://www.humaneworld.org/en/resources/how-safely-help-stray-animal";

// Each step says only what its linked sources say.
const STEPS = [
  {
    heading: "Stay safe around a scared dog",
    body:
      "A scared dog may crouch, tuck its tail, flatten its ears, or look away. Do not reach out to pet it. If it comes up to you, stay quiet and still, and do not run. If you cannot hold the dog safely, call your local animal control. In Austin, call 3-1-1 if the dog is sick or injured.",
    sources: [
      ["ASPCA: dog bite prevention", "https://www.aspca.org/pet-care/dog-care/dog-bite-prevention"],
      ["Humane World for Animals: helping a stray", HUMANE_WORLD],
      ["Austin Animal Services: found a pet", AUSTIN_FOUND_PET],
    ],
  },
  {
    heading: "Check for a tag",
    body:
      "If the dog is calm and lets you come close, look for a tag on its collar. It may show the owner's name and phone number. Leave the collar and the tag on the dog.",
    sources: [
      ["ASPCA: ID tags and lost pets", "https://www.aspca.org/pet-care/general-pet-care/finding-lost-pet"],
      ["Humane World for Animals: helping a stray", HUMANE_WORLD],
    ],
  },
  {
    heading: "Ask for a free microchip scan",
    body:
      "A microchip can lead to the owner even when there is no collar. Most vet clinics and animal shelters have a scanner, and they will usually scan a pet for free. In Austin, a fire station can scan too.",
    sources: [
      ["Best Friends Animal Society: microchips", "https://bestfriends.org/pet-care-resources/using-pet-microchips-find-lost-pets"],
      ["Austin Animal Services: found a pet", AUSTIN_FOUND_PET],
    ],
  },
  {
    heading: "Report the dog to your local shelter",
    body:
      "Do this even if you plan to keep the dog while you look, because the owner may call the shelter. In Austin, the city asks you to post the dog on Petco Love Lost, and to bring it to the shelter only if it is sick, injured, or in danger, or if you cannot keep it safely. Email the shelter for an intake appointment first. If the dog is sick or injured, call 3-1-1.",
    sources: [
      ["ASPCA: find your local shelter", "https://www.aspca.org/adopt-pet/find-shelter"],
      ["Humane World for Animals: helping a stray", HUMANE_WORLD],
      ["Austin Animal Services: found a pet", AUSTIN_FOUND_PET],
    ],
  },
];

export default function FoundADog() {
  usePageTitle("Found a dog?");
  return (
    <div className="app">
      <div className="app-frame">
        <header className="app-header">
          <Link to="/" className="logo logo-link" aria-label="Stay, home">
            <StayHeaderLogo />
          </Link>
        </header>
        <main className="app-main app-main--wide">
          <article className="case-article found-dog">
            <h1 className="result-behavior-heading">Found a dog?</h1>

            <ol className="found-dog__steps">
              {STEPS.map(({ heading, body, sources }) => (
                <li key={heading} className="case-article__section">
                  <h2 className="case-article__heading">{heading}</h2>
                  <p className="case-article__body">{body}</p>
                  <ul className="found-dog__sources" aria-label="Sources">
                    {sources.map(([label, url]) => (
                      <li key={url}>
                        <a href={url}>{label}</a>
                      </li>
                    ))}
                  </ul>
                </li>
              ))}
            </ol>

            <section className="found-dog__demo" aria-labelledby="pawmatch-title">
              <h2 className="case-article__heading" id="pawmatch-title">
                Try the PawMatch demo
              </h2>
              <p className="case-article__body">
                PawMatch is a research demo. It compares a dog photo with a research
                gallery. <strong>It does not search real lost-dog reports</strong>, so it
                cannot find the owner.
              </p>
              <p className="case-article__body">
                The first visit downloads 97 MB. Your photo stays on your device.
              </p>
              <a className="btn btn-secondary" href="https://bosc01.github.io/pawmatch/">
                Open the PawMatch demo
              </a>
            </section>
          </article>
        </main>
        <SiteFooter />
      </div>
    </div>
  );
}
