Implement the following specification independently in Python 3.12 using only the standard library. Use only the specification and visible fixture bytes included below. Do not read any other task, solution, verifier, record, implementation, or repository file. Write your standalone source to experiments/difficulty-ladder/spec/reimpl/a3/implementation.py; create no other files in the repository. Return the worker completion receipt when finished. Do not run task checks or inspect withheld cases.

# Tile canvas

Write /app/canvas.py for Python 3.12 (standard library only). Read one JSON object from stdin; print the final result as compact JSON using json.dumps(result, sort_keys=True, separators=(',', ':')) and a newline. Save the stdout for /app/tests/visible.json as /app/visible.out.

The input has width and height (positive integers at most 40) and commands (list of command objects). The canvas is initially filled with ".". Coordinates are (x,y), zero-based from the upper-left. A cell outside the bounds is ignored for drawing. Characters are single printable ASCII characters; "." is transparent only for the stamp operation. Integers may be negative unless constrained below.

State also includes a clip rectangle, initially the entire canvas; an offset (ox,oy), initially (0,0); and a stack of saved offset and clip states, initially empty. Commands are applied in order. Each command has "op" and the other fields listed below. There are no invalid commands; rectangles have positive w,h. All drawing writes overwrite existing cells, including ".". A drawing write is allowed only if the destination is inside both the canvas and clip rectangle. A drawing coordinate is in local space unless stated otherwise: add the current offset to it before testing canvas and clip.

- point(x,y,c): draw c.
- fill(x,y,w,h,c): draw c at all cells in the rectangle, inclusive x..x+w-1 and y..y+h-1.
- border(x,y,w,h,c): draw c on rectangle perimeter only (a one-cell-wide rectangle is all perimeter).
- checker(x,y,w,h,a,b): fill rectangle with a where (local x minus x + local y minus y) is even, else b.
- line(x1,y1,x2,y2,c): draw only horizontal, vertical, or 45-degree diagonal lines (inputs satisfy this), including both endpoints, in either direction.
- stamp(x,y,rows): rows is a nonempty list of equal-length nonempty strings. For every character not ".", draw at (x+column,y+row).
- copy(x,y,w,h,dx,dy): snapshot the w by h source rectangle from canvas (applying offset but ignoring clip; outside canvas is "."). Then draw the snapshot, including ".", with top-left (dx,dy) in local space. Overlap never changes the snapshot.
- mirror(x,y,w,h,axis): snapshot as for copy. If axis is "x", reverse each row; if "y", reverse order of rows. Draw the resulting rectangle back at x,y including ".".
- rotate(x,y,w,h,dx,dy): snapshot as for copy; rotate clockwise 90 degrees into a rectangle w cells high and h wide, then draw at dx,dy including ".".
- shift(dx,dy): add dx,dy to offset.
- clip(x,y,w,h): new clip is intersection of current clip and rectangle x,y,w,h after offset. Empty intersection permits no writes.
- resetclip: reset clip to entire canvas, leaving offset unchanged.
- save: push a copy of the current offset and clip rectangle.
- restore: pop saved state and replace current offset and clip; if stack empty, do nothing.
- flood(x,y,c): starting at the offset-adjusted cell (if writable), find the four-neighbor connected component of cells of the SAME character as that cell, restricted to canvas and clip. Replace the entire component with c. If c already equals that character or starting cell not writable, do nothing.

Final result object has "rows" (strings from top to bottom, each width characters), "offset" (two integers [ox,oy]), "depth" (number of saved states), and "counts" (map of characters present on the canvas to integer counts, including "." if present). The exact visible expected result is /app/tests/visible.expected.

Visible input (/app/tests/visible.json):

```json
{"commands":[{"c":"#","h":4,"op":"border","w":5,"x":0,"y":0},{"c":"-","op":"flood","x":2,"y":2},{"c":"X","op":"point","x":2,"y":1}],"height":4,"width":5}
```

Visible output (/app/tests/visible.expected):

```json
{"counts":{"#":14,"-":5,"X":1},"depth":0,"offset":[0,0],"rows":["#####","#-X-#","#---#","#####"]}
```
