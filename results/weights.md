## Weight sensitivity

Default weights: {'path': 10, 'walls': 4, 'tempo': 5, 'progress': 1}
Changed weights: {'path': 10, 'walls': 15, 'tempo': 5, 'progress': 1}

### Position 4

```
. . . . . . . . .
      - -        
. . .|. . . . . .
                 
. . .|. . 1 . . .
- -              
. . . . . . . . .
            - -  
. . . . . . . . .
                 
. . . . . 0 . . .
                 
. . . . . . . . .
  - -            
. . . . . . .|. .
                 
. . . . . . .|. .
```

- Player to move: 1, walls left (7, 7), distances (5, 6)
- Default weights choose: `('h', 0, 5)`
- walls=15 chooses: `('m', 32)`

### Position 11

```
. . . . . . . . .
  - -            
. . . . . . . . .
                 
. . . .|. . . .|.
                 
. . . .|1 . . .|.
                 
. . . . . . . . .
                 
. . . .|0|. . . .
                 
. . . .|.|. . . .
              - -
. . . . . . . . .
                 
. . . . . . . . .
```

- Player to move: 0, walls left (7, 7), distances (5, 5)
- Default weights choose: `('h', 6, 4)`
- walls=15 chooses: `('m', 40)`

### Position 12

```
. . . . . . . . .
                 
. . . . . . . . .
  - -            
. . . . . . . . .
                 
. . . . 1 . . . .
                 
. . . . . . . . .
                 
. . . . 0 . . . .
                 
. . . . . . . . .
                 
. .|. . . . . . .
                 
. .|. . . . . . .
```

- Player to move: 0, walls left (9, 9), distances (5, 5)
- Default weights choose: `('h', 6, 4)`
- walls=15 chooses: `('m', 48)`

