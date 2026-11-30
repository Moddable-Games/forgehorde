// Places (Define section, #places): buildings, streets, rooms and landmarks as their own objects
// (server/forge/locations.py, served at /api/locations), on the shared book page (book.js):
// the game's picture of each, where it stands on its map, photographs and scenes of it, its
// rooms and music, each kept or rejected here.
import { book } from "./book.js";

export const { render } = book({
  api: "/api/locations", hash: "#places", title: "Places", noun: "place", field: "place",
  lede: "Your locations: how each looks, where it stands and what is around it, and its pictures, rooms, music and clips. Tools and agents use only what you keep.",
  empty: "No places yet. Add one, then give it pictures, sounds or videos to keep or reject.",
  kinds: [["front", "Game picture", "image"], ["location", "On the map", "image"], ["photo", "Photo", "image"], ["scene", "In its street", "image"],
    ["interior", "Interior", "image"], ["map", "Map", "image"], ["music", "Music", "audio"], ["ambience", "Ambience", "audio"],
    ["effect", "Sound", "audio"], ["flythrough", "Flythrough", "video"], ["clip", "Clip", "video"]],
  faceKinds: ["front", "photo", "scene", "location"], groupBy: "", addAs: "photo",
  rolePlaceholder: "What it is, e.g. dance club on Centre's main street", describe: "How it looks, in words: used in prompts.",
  rules: false, voice: false,
});
