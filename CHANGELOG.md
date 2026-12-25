# Changelog

Notable changes of cubing-algs, newest first. How a version is published
is described in [RELEASING.md](RELEASING.md).

## Unreleased

### Changed (may break callers)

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
- A GIF at more than 100 frames per second (`Playback(frame_rate=120)`)
  raises `ValueError` before anything is drawn: the format cannot hold
  it, and every frame was written with no delay at all. The PNG frames
  written without Pillow take any rate.
- `render()`, `view()` and `animate()` take their options as
  `**options`: `inspect.signature` no longer lists them, and one that
  does not exist raises `UnknownOptionError`, a `ValueError`, where it
  raised `TypeError`. Every call that was valid stays valid.
- `render()`, `view()`, `animate()` and the subcommands drawing in 3D
  light the cube as a photographer's studio would, in a stickerless cube
  with rounded pieces, painted with the new palette `studio` when none is
  named. `lighting='classic', material='stickers'` gives the previous
  pictures back, byte for byte. A bare `Look(...)` keeps the classic
  lighting; `DEFAULT_LOOK` is now the studio, to be varied with
  `replace()`. The SVG and terminal outputs are unchanged.
- The extension of the path given to `animate()` says what is written:
  `.webp`, `.gif`, or `.png` for a numbered file per frame. Any other
  one raises `UnknownOptionError` before anything is drawn, where a GIF
  was written whatever the path said. Without any, a GIF still is.
- `Turn`, `build_turn` and `turn_coordinates` moved from
  `cubing_algs.display.gl.animation` to `cubing_algs.display.gl.turns`.
- `ease` moved from `cubing_algs.display.gl.animation` to
  `cubing_algs.display.feel`; `gif_image`, `gif_delays` and
  `check_gif_frame_rate` of `display.gl.encode` became `drawn_image`,
  `frame_delays` and `check_frame_rate`.
- `cubing_algs.display.gl.shaders` and the `CORE_ENV_*` constants are
  gone, the shaders being files now; `OffscreenTarget` lives in
  `display.gl.pipeline`, `pack_colors` became `pack_piece`, and the
  instances of a `Scene` hold the place of their piece;
  `Scene.pack_instances()` returns the bytes of each piece, in a list.
- The subcommands `apply` and `case` write a warning on the error output
  for a rendering option that no requested output reads, `--distance`
  without `--render` nor `--view` for instance. It was ignored in silence.

### Added

- The options of the 3D rendering are defined once, in
  `cubing_algs.display.options`, for every method and subcommand drawing
  a cube. New ones: `lighting` (a name or a `Look`), `move_duration`, and
  for `animate()` `frame_rate`, `loop`, `hold_start` and `hold_end`.
- `quality='poster'` follows the light from one bounce to the next, in
  every 3D output: true refraction in `glass`, colors spilling on one
  another, soft shadows. An image takes seconds rather than milliseconds;
  a window refines what it shows once nothing moves.
- `overlay` paints an analysis of the moves on the stickers: `mobility`
  (how often each was carried), `impact` (how far it went), `cycles` (the
  cycle its piece belongs to) or `ergonomics` (the effort of the moves
  that carried it). It tells of the algorithm, or of the history of a
  `VCube`, follows the pieces along an animation, and leaves alone what a
  mask hides, dims or marks. With one, the `impact_mask` of
  `Algorithm.render()` and `Algorithm.view()`, now `None` by default, is
  off unless it is `True`; without any, it is on as before. `cubing_algs.display.gl.legend()` and
  `Viewer.legend` give its title, its bounds and its colors.
- `trails` draws the way the stickers take through an algorithm, given as
  a string or an `Algorithm`, around the cube of every 3D output.
- `Algorithm.fingerprint()`, and the subcommand `fingerprint`: the same
  ribbons without the cube, the algorithm being repeated until every
  sticker is back at its place. `display.gl.closing_repetitions()` counts
  the times. Past 1000 moves both are cut, with a `UserWarning`.
- `VCube.strip()`, `Algorithm.strip()` and the subcommand `strip` draw
  every move of an algorithm, caught halfway and named, `columns` in a
  row, the legend of an `overlay` under them.
- `display.gl.Duel(cube, first, second, labels=...)` and the subcommand
  `duel` play two algorithms side by side, each in the time `ergonomics`
  estimates: `render()`, `animate()` and `view()`. A `DuelError` refuses
  two algorithms leaving the cube in different states, but with
  `check=False`.
- `display.gl.identicon(text)` and the subcommand `identicon` make the
  cube standing for a text: a scramble and options picked by its hash,
  from tables frozen by `version`. An option given to an output wins.
- `display.gl.Mosaic.from_image(path, width=44)` and the subcommand
  `mosaic` draw a photo with a wall of cubes, reduced to the colors of a
  palette: `render()` and `view()`, with the options of a picture that
  mean something on a wall, and `algorithm(row, column)`, the moves
  showing the face of a cube. `groups` gathers the cubes alike, and
  `assembly()` goes through them with what is done so far. Pillow reads
  the photo; `Mosaic.from_pixels()` and `Mosaic(faces)` do without. A
  `MosaicError` refuses what makes no wall.
- `show_3d()` and `play_3d()` draw the 3D cube in the terminal, on
  `VCube`, `Algorithm`, `display.gl.Duel` and `identicon()`, and
  `show_3d()` on `display.gl.Mosaic`: two pixels a character, in 24 bits,
  or true images where the environment announces a terminal reading the
  protocol of Kitty. The cursor comes back whatever happens, and what is
  redirected to a file is given the last image alone. `--terminal` does it
  for `apply`, `case`, `animate`, `duel`, `identicon` and `mosaic`.
- `Algorithm.to_wav(path)` and the subcommand `wav` write how an algorithm
  sounds: a note per face, on the dates of `timetable()`, played on a
  `voice` (`music-box`, `bass` or `glass`). It takes no extra.
- `to_model(path)` on `VCube`, `Algorithm` and `identicon()` writes a 3D
  object, `.glb` or `.usdz`, one node per piece, playing its moves; a
  `VCube` takes them as `moves`. `--model` does it for `apply`, `case`,
  `animate` and `identicon`. Only `marble`, `iridescent`, `lava` and
  `galaxy` need the `opengl` extra. Halos stay out of the file, and what
  USDZ cannot say is approximated.
- `to_html(path)` on `VCube`, `Algorithm`, `display.gl.Duel`,
  `display.gl.Mosaic` and `identicon()` writes a web page playing the
  cube in 3D, with the options of an animation, a `voice` and a `title`:
  one file of some 100 KiB, which asks nothing of the network and is
  drawn by the shaders of the library in a browser with WebGL 2. It needs
  no GPU nor the `opengl` extra to be written. The page of a mosaic is its
  assembly plan, to print or to tick. A `WebPage` comes back, which a
  notebook shows; `WebPage.gather()` puts several in one. `--html` does it
  for `apply`, `animate`, `case`, `duel`, `identicon` and `mosaic`.
- The subcommand `animate` no longer requires `--out` once it is given
  `--terminal`, `--model` or `--html`, and Ctrl-C leaves any subcommand with the
  code 130 rather than a traceback.
- A `Stage` takes a `corner`, for a viewer to draw in a part of a
  framebuffer and leave the rest alone.
- `feel`: `magnetic`, `spring` and `robot` turn the layers some other way
  than `smooth`, in animations and windows. A `Feel` says its `curve`.
- `shutter`, from 0 to 1, blurs what moves along its way, averaging
  several moments as light: up to 24 per image in a file, 4 in a window.
- `speed` plays the moves, the pauses and the timestamps faster or slower.
- `camera='director'` goes where each move is best seen, a little before
  it starts, and comes back; dragging the mouse takes it over in a
  window, and Space gives it back.
- `animate()` writes animated WebP files, in every color and with soft
  edges, without holding the frames in memory; `lossless` keeps every
  pixel. `dither` mixes the 256 colors of a GIF.
- `cubing_algs.display.gl.timetable()` gives the date and the duration of
  every move of an algorithm, without a GPU.
- `lighting='studio'`: a dome, three softboxes reflected by the plastic, a
  main light with soft shadows, layers turning included, and a tone
  mapping. `Look` gains `shading`, `key_strength` and `exposure`.
- `material='stickerless'`, plastic colored in the mass, beside
  `'stickers'`; both work under both lightings. A `Material` says
  `printed`, `roughness`, `metalness` and `coat`.
- Seven more materials: `frosted`, `metal`, `clay`, `marble`,
  `iridescent`, `lava` and `galaxy`, for every 3D output and under both
  lightings. A pattern goes with its piece when a layer turns, and `lava`
  and `galaxy` change with time, in a window at rest too. The colors of
  the cube are lost in `iridescent`, on purpose. A `Material`
  also says `scatter`, `tint`, `tinted`, `pattern`, `glow` and `flow`.
- `scenery`: `day`, `night`, `red`, `water` and `rose` stand the cube on a
  colored ground, with its shadow and its reflection, which never hides
  the cube and is gone once looked at from below. The cube is then drawn
  smaller and the image is opaque; in a transparent window, only the
  shadow and the reflection are drawn over the desktop. `none`, the
  default, changes nothing. A `Scenery` says `ground`, `key`, `shine` and
  `fill`.
- Three materials one sees into, or by: `glass`, `hologram`, whose hidden
  faces all show, and `neon`. The last two, `lava` and `galaxy` spill a
  halo around them, for which the cube is drawn a little smaller. A
  `Material` also says `body`, `halo`, `lit` and
  `shadow`.
- `shape`: `balls`, `pillow`, `twisted` and `apart`, at every size, for
  every 3D output, material, scenery and lighting. `apart` is the cube
  TAB opens in a window: the image holds it whole, and a viewer built
  with it starts open. A `Shape` says `rounding`, `pillow`, `twist` and
  `spread`.
- `drawing`: `comic`, `blueprint`, `riso` and `pixel` finish the picture in
  a graphic style, for every 3D output, material, shape, scenery and
  lighting; `photo`, the default, changes nothing. The edges are found
  from the pieces, not from their colors: two pieces of the same color
  are told apart. Dots, lines and pixels are shares of the image, and the
  background stays transparent without a scenery. A `Drawing` says
  `finish`, `flat`, `blank`, `line` and `pitch`.
- The `exposure` of a `Look` acts on the classic lighting too.
- Palette `studio`, saturated colors made for the studio lighting, for
  every output taking a palette.
- `Algorithm.render()`, `.view()` and `.animate()` take a `mask`, which
  replaces the impact mask, and `view()` an `image_size`, the side of a
  square window.
- `Presentation.from_options()`, `Playback.from_options()` and
  `Viewer.from_options()` build the objects of the backend from the same
  options, and `Viewer` takes them as fields.
- `case` takes `--mode`, which wins over the one of its step, and
  `--mask`; `apply` and `case` take `--window-size`, `--debug` and
  `--show-axes`.

### Fixed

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
- The keys of the viewer are the letters written on the keyboard, not
  their place on an American one: on an AZERTY keyboard `A` closed the
  window, `Q` did not, and `M` and `Z` played nothing. A keyboard of
  another alphabet is still read at the American place of its keys.
- A cube put in a `Viewer` (`viewer.cube = other`) takes its place among
  the moves pushed: the ones pushed before it, not drawn yet, were played
  on top of it. One put from another thread while the viewer loads the
  one before is no longer lost.
- `quality='poster'` solves the rounded edges of a piece from where the
  light meets its box: some were missed from afar, which left wrong
  pixels along the edges of a cube.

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
