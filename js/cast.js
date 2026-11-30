// People (Define section, #cast): characters as their own objects (server/forge/cast.py), on
// the shared book page (book.js). Tools and agents use only kept items
// (GET /api/cast/<id>/reference?pose=...).
import { book } from "./book.js";

export { urlOf } from "./book.js";
export const { render } = book({
  api: "/api/cast", hash: "#cast", title: "People", noun: "character", field: "character",
  lede: "Your characters: how they look, their characteristics, rules and voice, and their pictures, sounds and videos. Tools and agents use only what you keep.",
  empty: "No characters yet. Add one, then give it pictures, sounds or videos to keep or reject.",
  kinds: [["pose", "Pose", "image"], ["reference", "Reference", "image"], ["game", "Game art", "image"], ["faceset", "Faceset", "image"],
    ["scene", "Scene", "image"], ["voice", "Voice sample", "audio"], ["line", "Spoken line", "audio"], ["theme", "Theme music", "audio"],
    ["effect", "Sound they make", "audio"], ["motion", "Motion", "video"], ["clip", "Clip", "video"]],
  faceKinds: ["reference", "game", "pose", "scene"], groupBy: "pose", addAs: "reference",
  rolePlaceholder: "Role, e.g. street shaman of West", describe: "How they look, in words: used in prompts.",
  rules: true, voice: true,
});
