# Changelog

Notable changes of cubing-algs, newest first. How a version is published
is described in [RELEASING.md](RELEASING.md).

## Unreleased

### Changed (may break callers)

- The letters of `ALPHABET` (`get_letter`) are all drawn in green on red,
  where the two colors changed from one letter to the next, by the
  shortest moves for that drawing: 9.5 on average instead of 16.9. `A`,
  `G`, `J` and `N` have another shape. The algorithms of `C`, `D`, `G`,
  `J`, `L`, `N`, `O`, `U` and `V` end with a `y`, the red center in
  front, and the one of `S` with a `z2`, the yellow center on top. The
  sides of the cube are more mixed than they were.
- **The 3D rendering has another look by default.** `render()`, `view()`,
  `animate()` and the subcommands drawing in 3D light the cube as a
  photographer's studio would, in a stickerless cube with rounded pieces,
  painted with the new palette `studio` when none is named. The previous
  pictures are still there, byte for byte:

  ```python
  cube.render(lighting='classic', material='stickers')
  ```

  `palette='default'` gives the former colors under the new light. A bare
  `Look(...)` keeps the classic lighting; `DEFAULT_LOOK` is now the
  studio, to be varied with `replace()`. The SVG and terminal outputs are
  unchanged.
- Between two releases, `develop` carries a development number
  (`1.0.22.dev0` now): `cubing_algs.__version__` no longer gives the
  number of the last release to code that differs from it, and the CI
  fails when it does. A project that installs `cubing-algs` from
  `develop` and pins `cubing_algs==1.0.21` sees pip replace it by the
  version of PyPI: pin a floor, `cubing_algs>=1.0.21`.
- `scramble`, `scramble_edges_oriented` and `random_moves` raise
  `ValueError` for `iterations` of zero or below, where they returned
  one move; `None` still picks the length. The moves drawn with a seed
  are unchanged.
- A move whose time is not 1 to 19 digits (`R@` followed by 20 digits or
  more, or by anything else than digits) is invalid: `parse_moves`
  raises `InvalidMoveError` and `Viewer.push` returns `False`, where
  `Move.timed`, `pause_moves` or the viewer loop failed later on.
- `image()` raises `ValueError` for an `image_size` or a `distance` that
  is not a finite number (too large for a float, infinite or NaN), where
  it raised `OverflowError` or drew an SVG of `nan`.
- A `distance` of more than 1 000 000 raises `ValueError`, from `image()`
  as from every 3D output: the picture no longer changes that far, and it
  ended in a `ZeroDivisionError` or an `OverflowError`. So does any option
  of the 3D rendering given an integer too long for a float (`speed`,
  `move_duration`...).
- A GIF at more than 100 frames per second (`Playback(frame_rate=120)`)
  raises `ValueError` before anything is drawn: the format cannot hold
  it, and every frame was written with no delay at all. The PNG frames
  written without Pillow take any rate.
- `render()`, `view()` and `animate()` take their options as
  `**options`: `inspect.signature` no longer lists them, and one that
  does not exist raises `UnknownOptionError`, a `ValueError`, where it
  raised `TypeError`. Every call that was valid stays valid.
- `Playback` and `animate()` raise `ValueError` for a `hold_start` or a
  `hold_end` below 0, or that is not a number: such a hold was ignored.
- An image nothing can draw raises `ValueError` before anything is
  computed: an `image_size` below 0 or larger than what the GPU holds,
  where a `moderngl.Error` came out, and a `window_size` out of 1 to
  16384, a null one having raised `ZeroDivisionError`. An `image_size` of
  0 is still the default one.
- The extension of the path given to `animate()` says what is written:
  `.webp`, `.gif`, or `.png` for a numbered file per frame. Any other
  one raises `UnknownOptionError` before anything is drawn, where a GIF
  was written whatever the path said. Without any, a GIF still is.
- Inside `cubing_algs.display.gl`, names moved: `Turn`, `build_turn` and
  `turn_coordinates` from `animation` to `turns`, `ease` from `animation`
  to `cubing_algs.display.feel`, `OffscreenTarget` to `pipeline`.
  `gif_image`, `gif_delays` and `check_gif_frame_rate` of `encode` became
  `drawn_image`, `frame_delays` and `check_frame_rate`, and `pack_colors`
  became `pack_piece`. The module `shaders` and the `CORE_ENV_*` constants
  are gone, the shaders being files now. The instances of a `Scene` hold
  the place of their piece, and `Scene.pack_instances()` returns the bytes
  of each piece, in a list.
- The subcommands `apply` and `case` write a warning on the error output
  for a rendering option that no requested output reads, `--distance`
  without `--render` nor `--view` for instance. It was ignored in silence.

### Added

3D rendering, whose guide, `docs/rendering.md`, shows a picture of every
value:

- **To see it all**: `python -m cubing_algs showroom` opens a window whose
  keys walk through every value of every option, draw a combination at
  random, and give the Python and the command line of what is shown.
  `showroom --sheet page.html` writes the same looks on a page, each with
  its code to copy, for a machine without a screen. A value added to a
  registry is in both.
- **Films**: a section of the guide, and `examples/gl_film.py`, which plays
  an algorithm on a cube of glass or metal with a camera of its own.
- **The options** are defined once, in `cubing_algs.display.options`, for
  every method and subcommand drawing a cube. The `--help` of the
  subcommands lists their values and their defaults, and gives commands
  ready to be copied.
- **What the cube is made of**, `material`: `stickerless`, the default,
  `stickers`, `frosted`, `metal`, `clay`, `glass`, `hologram`, `neon`,
  `lava`, `galaxy`, `iridescent` and `marble`. A pattern goes with its
  piece when a layer turns, `lava` and `galaxy` change with time, in a
  window at rest too, and `hologram`, `neon`, `lava` and `galaxy` spill a
  halo, for which the cube is drawn a little smaller. The colors of the
  cube are lost in `iridescent`, on purpose.
- **Its form**, `shape`: `balls`, `pillow`, `twisted` and `apart`, at every
  size. `apart` is the cube TAB opens in a window: the image holds it
  whole, and a viewer built with it starts open.
- **Its light**, `lighting`, a name or a `Look`: `studio`, a dome, three
  softboxes the plastic reflects, a main light with soft shadows and a
  tone mapping, or `classic`. `Look` gains `shading`, `key_strength` and
  `exposure`, which acts on the classic lighting too. The palette
  `studio`, made for it, is there for every output taking a palette.
- **What surrounds it**, `scenery`: `day`, `night`, `red`, `water` and
  `rose` stand the cube on a colored ground, with its shadow and its
  reflection, which never hides the cube and is gone once looked at from
  below. The cube is then drawn smaller and the image is opaque; in a
  transparent window, only the shadow and the reflection are drawn over
  the desktop. `training` is the empty room of a fighting game, ruled on
  its ground and its walls, `training-dark` the same one with its lights
  out, and `space` has the cube float in the void, among a few stars. A
  `Scenery` of one's own takes them through `backdrop`, `ink` and `mark`.
- **The style of the image**, `drawing`: `comic`, `blueprint`, `riso` and
  `pixel`. The edges are found from the pieces, not from their colors.
  Dots, lines and pixels are shares of the image.
- **An analysis on the stickers**, `overlay`: `mobility` (how often each
  was carried), `impact` (how far it went), `cycles` (the cycle its piece
  belongs to) or `ergonomics` (the effort of the moves that carried it).
  It tells of the algorithm, or of the history of a `VCube`, follows the
  pieces along an animation, and leaves alone what a mask hides, dims or
  marks. With one, the `impact_mask` of `Algorithm.render()` and
  `Algorithm.view()`, now `None` by default, is off unless it is `True`;
  without any, it is on as before. `display.gl.legend()` and
  `Viewer.legend` give its title, its bounds and its colors.
- **How it is computed**, `quality`: `poster` follows the light from one
  bounce to the next: true refraction in `glass`, colors spilling on one
  another, soft shadows. An image takes seconds rather than milliseconds;
  a window refines what it shows once nothing moves.
- **How it moves**: `feel` (`smooth`, `magnetic`, `spring`, `robot`) says
  how a layer turns, `camera='director'` goes where each move is best
  seen, `shutter`, from 0 to 1, blurs what moves along its way, up to 24
  moments per image in a file and 4 in a window, `speed` plays the moves,
  the pauses and the timestamps faster or slower, and `move_duration`
  says how long a quarter turn lasts. Dragging the mouse takes the camera
  from the director, and Space gives it back.
- **The way of the stickers**: `trails` draws it around the cube, for an
  algorithm given as a string or an `Algorithm`, and
  `Algorithm.fingerprint()`, or the subcommand `fingerprint`, draws
  nothing else, the algorithm being repeated until every sticker is back.
  `display.gl.closing_repetitions()` counts the times. Past 1000 moves
  both are cut, with a `UserWarning`.
- **Animations**: `animate()` writes animated WebP files, in every color
  and with soft edges, without holding the frames in memory; `lossless`
  keeps every pixel. `dither` mixes the 256 colors of a GIF. `frame_rate`,
  `loop`, `hold_start` and `hold_end` are options.
- **The terminal**: `show_3d()` and `play_3d()` on `VCube`, `Algorithm`,
  `Duel` and `identicon()`, `show_3d()` on `Mosaic`, and `--terminal`: two
  pixels a character, in 24 bits, or true images where the environment
  announces a terminal reading the protocol of Kitty. The cursor comes
  back whatever happens, and what is redirected to a file is given the
  last image alone.
- **3D objects**: `to_model(path)` on `VCube`, `Algorithm` and
  `identicon()`, and `--model`, write a `.glb` or a `.usdz`, one node per
  piece, playing its moves; a `VCube` takes them as `moves`. Only
  `marble`, `iridescent`, `lava` and `galaxy` need the `opengl` extra.
  Halos stay out of the file, and what USDZ cannot say is approximated.
- **Web pages**: `to_html(path)` on `VCube`, `Algorithm`, `Duel`, `Mosaic`
  and `identicon()`, and `--html`, write one file of some 100 KiB playing
  the cube in 3D, with a `voice` and a `title`. It asks nothing of the
  network, and is drawn by the shaders of the library in a browser with
  WebGL 2; neither a GPU nor the `opengl` extra is needed to write it. The
  page of a mosaic is its assembly plan, to print or to tick. A `WebPage`
  comes back, which a notebook shows; `WebPage.gather()` puts several in
  one.
- **Sound**: `Algorithm.to_wav(path)` and the subcommand `wav` write a note
  per face, on the dates of `timetable()`, played on a `voice`
  (`music-box`, `bass` or `glass`). It takes no extra. A sound of more
  than ten minutes raises `ValueError` before it is computed.
- **Strips**: `VCube.strip()`, `Algorithm.strip()` and the subcommand
  `strip` draw every move of an algorithm, caught halfway and named,
  `columns` in a row, the legend of an `overlay` under them. Captions are
  written with the font of Pillow, 10.1 or later, which strips and duels
  require.
- **Duels**: `display.gl.Duel(cube, first, second, labels=...)` and the
  subcommand `duel` play two algorithms side by side, each in the time
  `ergonomics` estimates. A `DuelError` refuses two algorithms leaving the
  cube in different states, but with `check=False`.
- **Identicons**: `display.gl.identicon(text)` and the subcommand
  `identicon` make the cube standing for a text: a scramble and options
  picked by its hash, from tables frozen by `version`. An option given to
  an output wins.
- **Mosaics**: `display.gl.Mosaic.from_image(path, width=44)` and the
  subcommand `mosaic` draw a photo with a wall of cubes, reduced to the
  colors of a palette, and `algorithm(row, column)` gives the moves
  showing the face of a cube. `groups` gathers the cubes alike, and
  `assembly()` goes through them with what is done so far. Pillow reads
  the photo, a JPEG, PNG, WebP, GIF, BMP or TIFF and nothing else;
  `Mosaic.from_pixels()` and `Mosaic(faces)` do without. A `MosaicError`
  refuses what makes no wall, a photo of more pixels than Pillow opens
  (some 179 million), and one whose wall would hold more than 15,000
  cubes, the most that is drawn.
- **Dates**: `display.gl.timetable()` gives the date and the duration of
  every move of an algorithm, without a GPU.
- **Values of one's own**: `Material`, `Shape`, `Scenery`, `Drawing`,
  `Overlay`, `Feel` and `Voice` are described in `display.options`, and
  given in place of a name.
- **Masks and sizes**: `Algorithm.render()`, `.view()` and `.animate()`
  take a `mask`, which replaces the impact mask, and `view()` an
  `image_size`, the side of a square window. `case` takes `--mode`, which
  wins over the one of its step, and `--mask`; `apply` and `case` take
  `--window-size`, `--debug` and `--show-axes`.
- **For who builds on the backend**: `Presentation.from_options()`,
  `Playback.from_options()` and `Viewer.from_options()` read the same
  options, `Viewer` takes them as fields, and a `Stage` takes a `corner`,
  for a viewer to draw in a part of a framebuffer and leave the rest
  alone.

Command line:

- Ctrl-C leaves any subcommand with the code 130 rather than a traceback.
- A file that cannot be written is refused before anything is drawn, by
  an `Error:` line and the code 1 rather than a traceback. The methods
  writing a file raise their `OSError` as early.
- `animate` no longer requires `--out` once it is given `--terminal`,
  `--model` or `--html`.

- **Families of algorithms**: `python -m cubing_algs families OLL 27` sorts
  the algorithms of an F2L, AF2L, OLL or PLL case by what they do to the
  pieces, whatever the colors, the rotations they are written with and the
  angle they are played from. Each family is next to the cube it solves
  entirely, the most ergonomic algorithm first, after the moves to play
  before it. Those of a PLL are sorted by angle. Without a case, the whole
  collection is sorted, and the cases having a family in common are named.
  In Python, `sort_case()` and `find_shared_families()` of
  `cubing_algs.cases`.

- **Syntax highlighting**: in a terminal, the command line colors every
  algorithm it writes by what its moves are there for: the triggers, each
  its own (Sexy Move, Sledgehammer, Sune...), the slot insertions and
  extractions without bold, the AUFs, the rotations, the slices, the wide
  moves, the pauses, the times, and on a red background the moves in a row
  that could be one. The brackets of a commutator notation are colored by
  depth. `cases`, `case` and `families` list the triggers below, with
  their moves, and the new subcommand `highlight` names all it found in an
  algorithm. Nothing changes in a file or a pipe. In Python,
  `Algorithm.highlight()`, and `find_highlights()` of
  `cubing_algs.display.highlight` for the roles without any color.
- The highlighting knows more triggers than the ergonomics, whose scores
  are unchanged: those of the catalogue on any face, the wide slots
  (`r U r'`) and the chains of M and U moves.
- **What the colors tell** is chosen with `Algorithm.highlight(by=...)`
  and `highlight --by`: the role of the moves, the slots they leave open
  (`effect`), the hand playing them (`hands`) or their part in the
  commutators (`structure`). The subcommand `highlight` also draws the
  slots open after each move, with a bar where the first two layers are
  whole again: OLL 02 is two algorithms in a row. In Python,
  `compute_slot_map()` of `cubing_algs.display.slot_map`.

### Fixed

- An animation written as numbered PNG files and stopped before its end
  leaves none of them: the first ones passed for a shorter animation.
- For a left hand (`HandDominance.LEFT`), `M` and `M'` keep the weights
  they have for a right hand, `M` being its own mirror: they were
  swapped, so the mirror of an algorithm with an M slice, played by a
  left hand, did not have the comfort of the original.
- `Algorithm.memory`, `to_dict()` and the command `info` no longer raise
  `OverflowError` from 2 040 moves: the length score is then 0.
- `min_cube_size` of a move on the twentieth layer (`20R`, `20Rw`,
  `2-20Rw`) is 20, no longer 21, a size `VCube` and `impacts()` refuse.
- An angle of more than nine digits in a rotation (`y` followed by 309
  nines) no longer raises from `image()` or `render()`: it names no
  rotation, so the default framing is drawn, and the command line
  refuses it.
- A timestamp that is not finite (`NaN`, infinite) no longer freezes the
  animation of a `Viewer`: `Viewer.push` reads such an age as zero, and
  `MoveClock.age` as no stamp, without measuring it. An integer too
  large for a float is read the same way.
- The scramblers no longer draw the same scrambles in every process
  forked from one parent (a `multiprocessing` pool under Linux): the
  default generator is reseeded in each child. A `rng` passed by the
  caller is left alone.
- Two screenshots of a `Viewer` taken within the same second (`F12`, or
  `Viewer.screenshot()` without a path) no longer overwrite one another:
  the second is numbered (`cubing-algs-20261222-101500-2.png`).
- `OrientationTracker.update` ignores a quaternion that is no rotation (a
  component `NaN` or infinite, a null norm) and returns the target it
  had: the next frame of the `Viewer` raised `ZeroDivisionError`, or the
  cube was shown turned until `reset()`.
- The GPU backend draws the cube from any distance: `render()`,
  `animate()`, `view()` and `--distance` gave an empty image past about
  100, without an error. The images up to a distance of 96 are unchanged.
- A parameter an effect cannot use (`h-stripes(frequency=0)`,
  `dim(factor=abc)`, `set-font(color=red)`) is ignored and the default of
  the effect kept, as an unknown effect already is: displaying the cube
  raised `ZeroDivisionError`, `TypeError` or `ValueError`. So is a mode or
  a direction that does not exist (`shine(facelet_mode=middle)`), which
  was drawn as another one.
- The parameters of an effect read the scientific notation
  (`dim(factor=1e-1)`), and `vintage` and `shade-font` no longer write
  color components out of 0-255.
- A GIF lasts what its frame rate says, to a hundredth of a second: it
  played 10 % too fast at 30 frames per second and 40 % at 60. Those at
  10, 25 (the default), 50 and 100 are unchanged. A frame held longer
  than 655.35 seconds, the longest a GIF can say, is brought down to
  that, where `OverflowError` was raised.
- The palette of a GIF is picked from 2048 frames at the most, taken all
  along the animation: a timestamp an hour after the one before
  (`R@0 U@3600000`) filled the memory. A shorter animation, 80 seconds at
  the default frame rate, gives the same file as before.
- The keys of the viewer are the letters written on the keyboard, not
  their place on an American one: on an AZERTY keyboard `A` closed the
  window, `Q` did not, and `M` and `Z` played nothing. A keyboard of
  another alphabet is still read at the American place of its keys.
- A cube put in a `Viewer` (`viewer.cube = other`) takes its place among
  the moves pushed: the ones pushed before it, not drawn yet, were played
  on top of it. One put from another thread while the viewer loads the
  one before is no longer lost.

## 1.0.21 - 2026-12-20

[All the commits since 1.0.20](https://github.com/Fantomas42/cubing-algs/compare/v1.0.20...v1.0.21)

### Changed (may break callers)

- `parse_moves_cfop` is renamed `parse_moves_last_layer`.
- The memory analysis scores from 0.0 to 1.0, higher meaning easier to
  memorize (it was 0 to 100, lower meaning easier);
  `face_diversity_score` is renamed `face_familiarity_score`, and
  `compute_face_diversity_score` `compute_face_familiarity_score`.
- The ergonomic analysis is recalibrated: its scores, its ratings and its
  estimated times and TPS differ from those of 1.0.20.
  `ErgonomicsData.fingertrick_difficulty` (0.0 the easiest) is replaced by
  `fingertrick_comfort`, which reads the other way round (higher is
  easier), and `hand_balance_ratio` goes from 0.0 to 1.0, no longer to
  0.5. `compute_fingertrick_difficulty`, `estimate_tps_potential` and
  `calculate_trigger_bonus` are removed, `calculate_ergonomic_score` takes
  a single `ErgonomicScoreInputs`, and `TriggerMatch.variation_index`
  becomes `variation`, a `TriggerVariation` or `None`.
- The C extension is one module, `cubing_algs.extensions.rotate`, for
  every cube size, in place of `rotate_2x2x2`, `rotate_3x3x3` and
  `rotate_dynamic`.
- The AF2L cases no longer give a probability: the uniform 1/42 they
  claimed summed to 131 %.
- `kociemba` is no longer a dependency: the solver is native,
  `cubing_algs.extensions.twophase`. `VCube.to_algorithm`,
  `facelets_to_facelets_algorithm`, `cubies_to_cubies_algorithm` and
  the `kociemba` transform search the cube together with its rotations
  and its inverse: their solutions differ from those of `kociemba`
  1.2.1, shorter on average (about 20 moves instead of 20.7 on scrambled
  cubes), and a cube a few moves away gets a solution as short: after
  its first solution, the search goes on for a fixed budget of nodes.
  `facelets_to_facelets_phases` keeps the solutions of 1.2.1, but from
  a solved cube to itself it returns no move instead of 13.
  `KOCIEMBA_SOLVED_SPECIAL_CASE` is removed, and the messages of the
  solver errors change.
- Three names that nothing used any more are removed:
  `find_innermost_brackets` of `cubing_algs.commutator_conjugate`,
  `FACE_CORNERS_INDEX` of `cubing_algs.constants` and
  `SOLVED_CUBIES_3x3x3` of `cubing_algs.solved_state`
  (`get_solved_cubies(3)` gives its value).
- Two parameters of `cubing_algs.structure` that nothing used are removed:
  `nesting_depth` of `detect_structures` and `classify_conjugate`, and
  `offset` of `compress_recursive`.
- The structure search is rewritten: `detect_commutator`,
  `detect_conjugate`, `is_inverse_at` and `BoundedCache` of
  `cubing_algs.structure` are removed (`detect_structures` stays the way
  in), `classify_commutator` no longer takes an `inverse_cache`, and
  `score_structure` takes the lengths of the setup and of the action, not
  the algorithms.
- Eleven masks of `cubing_algs.display.masks` shared their name with a
  mask of `cubing_algs.masks`, of another meaning, and are renamed, with
  no alias: `CMLL_MASK`, `CROSS_BOTTOM_MASK`, `CROSS_TOP_MASK`,
  `F2L_MASK`, `F2L_BL_MASK`, `F2L_BR_MASK`, `F2L_FL_MASK`,
  `F2L_FR_MASK`, `LSE_MASK`, `OLL_MASK` and `PLL_MASK` become
  `CMLL_DISPLAY_MASK`, `CROSS_BOTTOM_DISPLAY_MASK` and so on. Their
  values do not change, nor do the names in `cubing_algs.masks`.
- Six other masks leave `cubing_algs.display.masks`. `EMPTY_MASK`,
  `FULL_MASK`, `L3_MASK` and `F2L_LL_MASK` are in `cubing_algs.masks`
  with the same value; `F2L_CLL_MASK` and `F2L_ELL_MASK` are there too,
  but with another value than the display masks had.
- The fourteen conversions of `cubing_algs.transform.wide` and
  `cubing_algs.transform.slice`, which hold on a 3x3x3 only, say so in
  their name, with no alias: `3x3x3` goes before `_moves`.
  `unwide_slice_moves`, `unwide_rotation_moves`, `rewide_moves`,
  `rewide_timed_moves`, `unslice_wide_moves`, `unslice_rotation_moves`,
  `reslice_moves`, `reslice_timed_moves`, and `reslice_m_moves`,
  `reslice_m_timed_moves` and their `s` and `e` counterparts become
  `unwide_slice_3x3x3_moves`, `unwide_rotation_3x3x3_moves` and so on.
  What they do does not change.

### Added

- GPU rendering in `cubing_algs.display.gl` (`opengl` extra): PNG
  pictures, GIF animations and an interactive viewer, reached through
  `VCube.render()` / `.view()` / `.animate()` and the same three on
  `Algorithm`; masks that hide centers, corners or edges, an exploded
  view, the ballcore style, orientation tracking from a gyroscope.
- A command line, `python -m cubing_algs`: `parse`, `metrics`, `apply`,
  `animate`, `transform`, `cases`, `case` and `info` (the whole
  analysis as JSON).
- Display masks: oriented pieces, EO, L6EO, L10P, F2L by slot,
  alternate F2L and AF2L, reviewed CLL, ELL and last layer modes;
  dimmed facelets lose luminance instead of becoming transparent.
- A mirror mode for the isometric SVG/PNG pictures.
- A native two-phase solver, after the Two-Phase Algorithm and the Java
  package of Herbert Kociemba (credit: Two-Phase Algorithm and its Java
  reference implementation © Herbert Kociemba, kociemba.org): no
  dependency, no table written to disk, solves in parallel threads,
  about twice as fast as `kociemba` 1.2.1, and Ctrl-C stops a search
  running in the main thread, not in another one.
  `VCube.to_algorithm`, `facelets_to_facelets_algorithm`,
  `cubies_to_cubies_algorithm` and `facelets_to_facelets_phases` take a
  `max_length`, a `time_budget` (`math.inf` for no limit) and a
  `target_length`, the search going on for shorter solutions until one
  is short enough, or with `0`, until the shortest; given neither of the
  last two, a search gives up after 1000 seconds, as `kociemba` 1.2.1
  did, with `SolutionNotFoundError`;
  `facelets_to_facelets_phases` returns the two phases apart; one error
  per cause, deriving from `InvalidFaceletsSolveError` and naming the
  faulty cube (`FaceletsColorCountError`, `FaceletsOrientationError`,
  `MissingEdgeError`, `MissingCornerError`, `EdgeFlipError`,
  `CornerTwistError`, `PermutationParityError`, `SolutionNotFoundError`).
- Solving a part of the cube: `VCube.to_partial_algorithm(other, mask)`
  and `facelets_to_facelets_partial`, where `?` is an unknown facelet of
  the source or of the destination. A cross, with a pair or without, gets
  a shortest solution in a few milliseconds; past a budget, as for a
  whole F2L, the two phases take over, which `is_fallback` tells next to
  the algorithm. `PartialFaceletsError` tells that no cube shows the
  known facelets.
- Python 3.13, 3.14 and 3.15 are supported and tested.

### Improved

- Ergonomics: triggers integrated, a temporal model, hand dominance
  made symmetric; timed algorithms handled by the ergonomics, memory
  and structure analyses.
- Speed: a faster analysis layer and C extension, `optimize_triple_moves`
  and the undo of moves.
- Case data: new and refined OLL, PLL, F2L and AF2L algorithms; every
  case algorithm solves its own case; the Winter and Summer Variation
  preparations are no longer swapped.
- Typing: full type hints, checked by `mypy --strict` and pyright.

### Fixed

- Parsing: listed moves are joined with a space, the layer prefix of a
  move is validated as the native kernel does, refused input is escaped
  in logs and error messages, a move with two times (`@1@1`) is refused
  with `InvalidMoveError`, and the layer number opening a group no longer
  modifies what it follows: `R(2U)2` reads `R 2U 2U`, not `R2 U 2U`.
  A group with a modifier may hold groups without any: `((R U) F)2`
  reads `R U F R U F` instead of being refused.
- `VCube`: `undo(0)` is a no-op, `to_algorithm` brings a rotated source
  back to UF, the facelets are checked before reaching kociemba,
  `check_moves` joins the logged moves with a space.
- Bounded work: the cache of `Move` instances, the slopes of structure
  detection and the bracket expansion have a ceiling; the structure of
  an algorithm is found in a time linear in its length, a commutator or
  a conjugate whose second part (`B` in `[A, B]` and `[A: B]`) is longer
  than 60 moves left out; parentheses are expanded without rescanning the
  text, and refused past a bound on the characters they copy. The
  brackets and the parentheses of a text share this bound, 320,000
  characters or 8 times the length of a longer text: hundreds of nested
  brackets raise `InvalidMoveError` at once instead of running for
  seconds.
- `scramble_with_piece_constraints` holds every constraint, buffer pieces
  included, and raises `InvalidPieceSpecError` only when no cube
  satisfies them all; cycles are counted up to a whole cube rotation.
- The Ortega cases are drawn on a 2x2x2 by the `case` command, and their
  optimal HTM, STM and cycles are the best of their algorithms on a
  2x2x2; `Case.cube_size` gives the size of the cube of a case.
- A case hands out a copy of its algorithms on every read: modifying one
  in place no longer changes the case for the whole process.
- `Algorithm.copy()` is twice as fast.
- `cubies_suggested_approach` no longer tells "PLL case" of an
  algorithm that misorients the pieces it moves, such as Sune.
- The `repr()` of a `VCube` that is not a 3x3x3 names its size: evaluated,
  it gives back a cube of the same facelets instead of raising
  `InvalidCubeStateError`.
- The QTM distance of `impacts()` counts 4 quarter turns, not 2, for an
  edge facelet gone to the far side of the opposite face (`U2` to `D2`).
- `VCube.image()` and the GPU rendering draw an unknown facelet (`?`) in
  the color the terminal gives it, instead of raising `KeyError`.

### Tooling

- The CI runs weekly, mypy and ruff block it, Dependabot watches the
  actions; the GL tests are skipped without the `opengl` extra.
- The Python examples of the README are run by the tests and the outputs
  they show compared with the real ones, the GPU ones compiled only.
- The release checks the tag against `__version__`, tests the built
  wheels, and publishes from a separate job that can be run again.

## 1.0.20 and earlier

No changelog was kept. Each version is a git tag, `v1.0.20` down to the
first: `git log v1.0.19..v1.0.20` lists the changes of `1.0.20`, and
`git tag --list 'v*'` lists the versions.
