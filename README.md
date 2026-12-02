# CS143A Project 4 — Segmented Memory & Virtual Address Translation

Builds on your Project 2/3 `kernel.py`. Implement a **best-fit segmented memory allocator** and an **MMU** that translates virtual to physical addresses.

- Language: Python (tested with 3.10.12). Standard library only; no third-party code.
- Group assignment. Do not share final solutions outside your group.
- Semaphores and mutexes are not used in this project. See [Choosing your starting point](#choosing-your-starting-point) below.
- **Submit only `kernel.py`** (exact name) to Gradescope. Unlimited resubmissions; the latest one is graded.

## Contents of this folder

```
kernel.py             # starter kernel (your Project 3 kernel with the Project 4 changes applied)
simulator.py          # new simulator (replaces the P3 one)
simulations/          # *.json test inputs (replace the old ones)
correct_output/       # expected logs, one per simulation
```

Simulations: `BestFit1-4`, `EnoughMemory1-2`, `NotEnoughMemory1-2`, `BadAddresses1-2`.

Run: `python simulator.py simulations/BestFit1.json out.txt [--no-student-logs]`, then diff `out.txt` against `correct_output/BestFit1.txt`.
Put `kernel.py` in the same directory as `simulator.py`, because the simulator does `from kernel import Kernel, MMU`.

## Choosing your starting point

You have two options:

1. **Use the starter `kernel.py` in this folder.** It is a working Project 3 kernel that already has all the changes listed under "Required changes to `kernel.py`" below. The `MMU` is a stub that always returns `None`, so you only need to write the allocator and the translation.
2. **Use your own kernel from Project 2 or 3.** You must apply the changes below yourself, and you must also **switch the Priority scheduler to the Project 4 rule** described next.

### Priority rule change (Project 4)

In Projects 2 and 3 the process with the **highest** priority number ran first. In Project 4 it is reversed:

> **The process with the LOWEST priority number has the highest priority** (priority 2 runs before priority 20). Ties still go to the lowest PID. The scheduler is still preemptive. This applies to Priority scheduling only and does not affect FCFS, RR or Multilevel. The starter `kernel.py` already uses the Project 4 rule.

## Required changes to `kernel.py`

1. `Kernel.__init__`
   ```python
   def __init__(self, scheduling_algorithm: str, logger, mmu: "MMU", memory_size: int)
   ```
   `memory_size` is the total physical memory in bytes. `mmu` is the instance the simulator created.

2. `Kernel.new_process_arrived`
   ```python
   def new_process_arrived(self, new_process: PID, priority: int, process_type: str,
                           stack_memory_needed: int, heap_memory_needed: int) -> PID
   ```
   Sizes are in bytes. Return `-1` to reject the process if memory cannot be allocated.

3. New class `MMU`, placed outside `Kernel` (e.g. at the bottom of the file). Do not rename it or change its signatures.
   ```python
   class MMU:
       def __init__(self, logger):
           pass
       def translate(self, address: int, pid: PID) -> int | None:
           return None   # None => segfault
   ```
   The simulator creates the `MMU` before the `Kernel`.

## What to implement

### 4.1 Best-fit allocator

- Each process has two separate regions, **stack** and **heap**. Each needs its own contiguous physical block, and the two blocks need not be adjacent.
- Pick the **smallest hole** that is large enough. On a tie, pick the hole with the **lowest address**.
- **Allocate the stack first, then the heap.** The order affects which holes are best.
- A heap request of 0 bytes means no heap is allocated.
- The first **10 MB (10485760 bytes)** is reserved for the kernel, so allocation starts at 0xA00000.
- If either region does not fit, return `-1`. The simulator logs "Unable to allocate memory for new process. Dropping process." (Don't leave a half-allocated process behind: free the stack block if the heap fails.)
- On process exit, free its segments. Adjacent free holes must be **coalesced** into one.

### 4.2 Virtual address translation (MMU)

- Stack: top at `0xEFFFFFFF`, **grows down**. A 1 MB stack covers `0xEFF00000`–`0xEFFFFFFF`.
- Heap: starts at `0x20000000`, **grows up**. A 1 MB heap covers `0x20000000`–`0x200FFFFF`.
- `translate(address, pid)` returns the physical address, which is the segment's physical base plus the offset into the segment.
- If the address is not in the process's stack or heap range, return `None`. The simulator then logs a segfault and forcibly exits the process via `syscall_exit`.

## How the simulator uses it

- Memory sizes come from the JSON fields `needed_stack_memory_MB` (default 10) and `needed_heap_memory_MB` (default 0).
- Total RAM comes from `memory_size_MB` (default 1000).
- Accesses are listed in `memory_access` as `{"0xADDR": cpu_time}`. The simulator calls `mmu.translate(addr, pid)` when the process reaches that CPU time.
- You can log with `logger.log(...)`. These lines appear as `#` lines in the log. Use `--no-student-logs` to suppress them when diffing.
