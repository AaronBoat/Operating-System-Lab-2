### Fill in the following information before submitting
# Group id: 
# Members: 



from collections import deque
from dataclasses import dataclass

# PID is just an integer, but it is used to make it clear when a integer is expected to be a valid PID.
PID = int

BACKGROUND: str = "Background"
FOREGROUND: str = "Foreground"

# This class represents the PCB of processes.
# It is only here for your convinience and can be modified however you see fit.
class PCB:
    pid: PID
    priority: int
    num_quantum_ticks: int
    process_type: str

    def __init__(self, pid: PID, priority: int, process_type: str):
        self.pid = pid
        self.priority = priority
        self.num_quantum_ticks = 0
        self.process_type = process_type

    def __str__(self):
        return f"({self.pid}, {self.priority})"
    
    def __repr__(self):
        return f"({self.pid}, {self.priority})"

# A counting semaphore. `waiting` holds the PCBs of processes blocked in p().
@dataclass
class Semaphore:
    value: int
    waiting: list[PCB]

# A mutex is a binary semaphore that starts unlocked (value 1).
class Mutex:
    semaphore: Semaphore

    def __init__(self):
        self.semaphore = Semaphore(1, [])

RR_QUANTUM_TICKS: int = 4
ACTIVE_QUEUE_NUM_TICKS: int = 20
KERNEL_RESERVED = 0xA00000

MULTILEVEL: str = "Multilevel"
RR: str = "RR"
FCFS: str = "FCFS"
PRIORITY: str = "Priority"

# This class represents the Kernel of the simulation.
# The simulator will create an instance of this object and use it to respond to syscalls and interrupts.
# DO NOT modify the name of this class or remove it.
class Kernel:
    scheduling_algorithm: str
    ready_queue: deque[PCB]
    waiting_queue: deque[PCB]
    running: PCB
    idle_pcb: PCB
    fcfs_ready_queue: deque[PCB]
    rr_ready_queue: deque[PCB]
    active_queue: str
    active_queue_num_ticks: int
    semaphores: dict[int, Semaphore]
    mutexes: dict[int, Mutex]

    # Called before the simulation begins.
    # Use this function to initilize any variables you need throughout the simulation.
    # DO NOT rename or delete this method. DO NOT change its arguments.
    def __init__(self, scheduling_algorithm: str, logger, mmu: "MMU", memory_size: int):
        self.mmu = mmu
        self.memory_size = memory_size
        self.scheduling_algorithm = scheduling_algorithm
        self.ready_queue = deque()
        self.waiting_queue = deque()
        self.idle_pcb = PCB(0, 0, "Foreground")
        self.running = self.idle_pcb
        self.logger = logger
        self.fcfs_ready_queue = deque()
        self.rr_ready_queue = deque()
        self.active_queue = FOREGROUND
        self.active_queue_num_ticks = 0
        self.semaphores = dict()
        self.mutexes = dict()

        """
        Allocator list describes free holes of memory.
        Each tuple represents (start, size) and the list is initialized to (reserved, memory-reserved)
        since fresh memory starts after the reserved area and its size is everything but the reserved space.
        
        allocations dict tracks which process belongs to which memory block
        each entry is {PID, (stackbase, stacksize, heapbase, heapsize)}
        """
        self.holes: list[tuple[int, int]] = [(KERNEL_RESERVED, memory_size - KERNEL_RESERVED)]
        self.allocations: dict[PID, tuple[int, int, int, int]] = {}

    # This function is triggered every time a new process has arrived.
    # new_process is this process's PID.
    # priority is the priority of new_process.
    # DO NOT rename or delete this method. DO NOT change its arguments.
    def new_process_arrived(self, new_process: PID, priority: int, process_type: str, stack_memory_needed: int, heap_memory_needed: int) -> PID:
        stack_base = self.best_fit(stack_memory_needed)                                       # allocating for the stack
        if stack_base is None: return -1
        
        heap_base = 0
        if heap_memory_needed > 0:
            heap_base = self.best_fit(heap_memory_needed)                                     # allocating for the heap
            if heap_base is None:                                                             # best_fit() returns None when no hole is big enough for the heap
                self.free_block(stack_base, stack_memory_needed)                              # need to free the stack block since heap wasn't successful
                return -1

        self.allocations[new_process] = (stack_base, stack_memory_needed, heap_base, heap_memory_needed)
        
        
        self.ready_queue.append(PCB(new_process, priority, process_type))
        if self.scheduling_algorithm == MULTILEVEL and self.running is self.idle_pcb:
            self.active_queue_num_ticks = 0
        self.choose_next_process()
        return self.running.pid  

    # This function is triggered every time the current process performs an exit syscall.
    # DO NOT rename or delete this method. DO NOT change its arguments.
    def syscall_exit(self) -> PID:
        if self.running is not self.idle_pcb:
            alloc = self.allocations.pop(self.running.pid, None)
            if alloc:
                stack_base, stack_size, heap_base, heap_size = alloc
                self.free_block(stack_base, stack_size)
                self.free_block(heap_base, heap_size)

        self.running = self.idle_pcb
        self.choose_next_process()
        return self.running.pid
    
    # This function is triggered when the currently running process requests to change its priority.
    # DO NOT rename or delete this method. DO NOT change its arguments.
    def syscall_set_priority(self, new_priority: int) -> PID:
        self.running.priority = new_priority
        self.choose_next_process()
        return self.running.pid


    # This is where you can select the next process to run.
    # This function is not directly called by the simulator and is purely for your convinience.
    # It is not required to actually use this function but it is recommended.
    def choose_next_process(self):
        if self.scheduling_algorithm == FCFS:
            self.fcfs_chose_next_process(self.ready_queue)
        elif self.scheduling_algorithm == PRIORITY:
            if len(self.ready_queue) == 0:
                return
            
            if self.running is not self.idle_pcb:
                self.ready_queue.append(self.running)

            next_process = pop_max_priority(self.ready_queue)
            self.running = next_process
        elif self.scheduling_algorithm == RR:
            self.rr_chose_next_process(self.ready_queue)
        elif self.scheduling_algorithm == MULTILEVEL:
            # Move everything in standard ready queue to proper queues
            while len(self.ready_queue) > 0:
                pcb = self.ready_queue.popleft()
                if pcb.process_type == FOREGROUND:
                    self.rr_ready_queue.append(pcb)
                elif pcb.process_type == BACKGROUND:
                    self.fcfs_ready_queue.append(pcb)
                else:
                    print("Unknown process type")
            
            if self.active_queue == FOREGROUND:
                # RR queue
                self.rr_chose_next_process(self.rr_ready_queue)
            elif self.active_queue == BACKGROUND:
                # FCFS queue
                self.fcfs_chose_next_process(self.fcfs_ready_queue)
            if self.running is self.idle_pcb:
                self.switch_active_queue()
                if self.active_queue == FOREGROUND:
                    # RR queue
                    self.rr_chose_next_process(self.rr_ready_queue)
                elif self.active_queue == BACKGROUND:
                    # FCFS queue
                    self.fcfs_chose_next_process(self.fcfs_ready_queue)
        else:
            print("Unknown scheduling algorithm")

    def rr_chose_next_process(self, queue: deque[PCB]):
        if self.running is self.idle_pcb:
            if len(queue) == 0:
                return
        
            self.running = queue.popleft()
        elif exceeded_quantum(self.running):
            queue.append(self.running)
            self.running = queue.popleft()

    def fcfs_chose_next_process(self, queue: deque[PCB]):
        if len(queue) == 0:
            return
        
        if self.running is self.idle_pcb:
            self.running = queue.popleft()

    def switch_active_queue(self):
        self.active_queue_num_ticks = 0
        if self.active_queue == FOREGROUND:
            if len(self.fcfs_ready_queue) == 0:
                return
            self.logger.log(f"Switching queue to Background")
            if self.running is not self.idle_pcb:
                if exceeded_quantum(self.running):
                    self.rr_ready_queue.append(self.running)
                    self.running = self.idle_pcb
                else:
                    self.rr_ready_queue.appendleft(self.running)
                    self.running = self.idle_pcb
            self.active_queue = BACKGROUND
        elif self.active_queue == BACKGROUND:
            if len(self.rr_ready_queue) == 0:
                return
            self.logger.log(f"Switching queue to Foreground")
            if self.running is not self.idle_pcb:
                self.fcfs_ready_queue.appendleft(self.running)
                self.running = self.idle_pcb
            self.active_queue = FOREGROUND
        else:
            print("Unknown active queue")

    # This function represents the hardware timer interrupt.
    # It is triggered every 10 milliseconds and is the only way a kernel can track passing time.
    # Do not use real time to track how much time has passed as time is simulated.
    # DO NOT rename or delete this method. DO NOT change its arguments.
    def timer_interrupt(self) -> PID:
        self.running.num_quantum_ticks += 1
        self.active_queue_num_ticks += 1
        if self.scheduling_algorithm == RR:
            self.choose_next_process()
        elif self.scheduling_algorithm == MULTILEVEL:
            if self.active_queue_num_ticks >= ACTIVE_QUEUE_NUM_TICKS:
                self.switch_active_queue()
            self.choose_next_process()
        return self.running.pid 

    # Shared by semaphore p() and mutex lock().
    # If a unit is available, take it and keep running. Otherwise block the running
    # process on this semaphore and let the scheduler pick another process.
    def semaphore_p(self, semaphore: Semaphore):
        if semaphore.value > 0:
            semaphore.value -= 1
            return
        semaphore.waiting.append(self.running)
        self.running = self.idle_pcb
        self.choose_next_process()

    # Shared by semaphore v() and mutex unlock().
    # If nobody is waiting, return the unit. Otherwise hand it directly to one waiting
    # process (so the value does not change) and make that process ready again:
    #   - Priority: release the highest-priority waiter (ties -> lowest PID); because
    #     Priority is preemptive, choose_next_process may switch to it immediately.
    #   - FCFS / RR: release the waiter with the lowest PID. It joins the back of the
    #     ready queue and does not preempt the running process. Its quantum counter is
    #     reset so that under RR it gets a fresh 40 ms quantum when it next runs.
    def semaphore_v(self, semaphore: Semaphore):
        if len(semaphore.waiting) == 0:
            semaphore.value += 1
            return
        if self.scheduling_algorithm == PRIORITY:
            released = pop_max_priority(semaphore.waiting)
        else:
            released = pop_min_pid(semaphore.waiting)
        released.num_quantum_ticks = 0
        self.ready_queue.append(released)
        self.choose_next_process()

    # This method is triggered when the currently running process requests to initialize a new semaphore.
    # DO NOT rename or delete this method. DO NOT change its arguments.
    def syscall_init_semaphore(self, semaphore_id: int, initial_value: int):
        self.semaphores[semaphore_id] = Semaphore(initial_value, [])

    # This method is triggered when the currently running process calls p() on an existing semaphore.
    # DO NOT rename or delete this method. DO NOT change its arguments.
    def syscall_semaphore_p(self, semaphore_id: int) -> PID:
        self.semaphore_p(self.semaphores[semaphore_id])
        return self.running.pid

    # This method is triggered when the currently running process calls v() on an existing semaphore.
    # DO NOT rename or delete this method. DO NOT change its arguments.
    def syscall_semaphore_v(self, semaphore_id: int) -> PID:
        self.semaphore_v(self.semaphores[semaphore_id])
        return self.running.pid

    # This method is triggered when the currently running process requests to initialize a new mutex.
    # DO NOT rename or delete this method. DO NOT change its arguments.
    def syscall_init_mutex(self, mutex_id: int):
        self.mutexes[mutex_id] = Mutex()

    # This method is triggered when the currently running process calls lock() on an existing mutex.
    # DO NOT rename or delete this method. DO NOT change its arguments.
    def syscall_mutex_lock(self, mutex_id: int) -> PID:
        self.semaphore_p(self.mutexes[mutex_id].semaphore)
        return self.running.pid

    # This method is triggered when the currently running process calls unlock() on an existing mutex.
    # DO NOT rename or delete this method. DO NOT change its arguments.
    def syscall_mutex_unlock(self, mutex_id: int) -> PID:
        self.semaphore_v(self.mutexes[mutex_id].semaphore)
        return self.running.pid


    """Allocator Helpers"""
    def best_fit(self, size:int) -> int|None:
        best_i = None
        for i, (start, hole_size) in enumerate(self.holes):
            if hole_size >= size:
                if best_i is None or hole_size < self.holes[best_i][1]:                 # < instead of <= since self.holes is addressed sorted
                    best_i = i                                                          # and we want to enforce the lowest address tiebreaker
    
        if best_i is None: return None
        start, hole_size = self.holes[best_i]
        if hole_size == size: del self.holes[best_i]                                    # exact fit -> remove the entire hole
        else: self.holes[best_i] = (start + size, hole_size - size)                     # for non-exact fits, update the hole to start 'size' bytes later
        return start                                                                    # and be 'size' bytes smaller


    def free_block(self, start: int, size: int):
        if size == 0: return
        self.holes.append((start, size))                                                # add the free memory block
        self.holes.sort()
    
        merged = [self.holes[0]]                                                        # merged is the new cleaned up list for coalescing free memory
        for cur_start, cur_size in self.holes[1:]:                                      # skip the first memory hole since it's already in merged[]
            prev_start, prev_size = merged[-1]
            if prev_start + prev_size == cur_start:                                     # does the prev hole END where this hole STARTS?
                merged[-1] = (prev_start, prev_size + cur_size)                         # if it does, update the hole in merged[] and coalesce it with this one
            else: merged.append((cur_start, cur_size))                                  # if not, add to merged[] as a separate hole
        self.holes = merged                                                             # update self.holes


def exceeded_quantum(pcb: PCB) -> bool:
    if pcb.num_quantum_ticks >= RR_QUANTUM_TICKS:
        pcb.num_quantum_ticks = 0
        return True
    else:
        return False


# NOTE: in Project 4 the LOWEST priority number is the HIGHEST priority (unlike Projects 2/3).
# Ties go to the lowest PID.
def pop_max_priority(pcbs: list[PCB]) -> PCB:
    max_index = 0
    for i in range(1, len(pcbs)):
        process = pcbs[i]
        if process.priority < pcbs[max_index].priority:
            max_index = i
        elif process.priority == pcbs[max_index].priority and process.pid < pcbs[max_index].pid:
            max_index = i
    popped = pcbs[max_index]
    del pcbs[max_index]
    return popped

def pop_min_pid(pcbs: list[PCB]):
    lowest_pid_i = 0
    for i in range(1, len(pcbs)):
        if pcbs[i].pid < pcbs[lowest_pid_i].pid:
            lowest_pid_i = i
    popped = pcbs[lowest_pid_i]
    del pcbs[lowest_pid_i]
    return popped


# This class represents the MMU of the simulation.
# The simulator will create an instance of this object and use it to translate memory accesses.
# DO NOT modify the name of this class or remove it.
class MMU:
    # Called before the simulation begins (even before kernel __init__).
    # Use this function to initialize any variables you need throughout the simulation.
    # DO NOT rename or delete this method. DO NOT change its arguments.
    def __init__(self, logger):
        pass

    # Translate the virtual address to its physical address.
    # If it is not a valid address for the given process, return None which will cause a segmentation fault.
    # If it is valid, translate the given virtual address to its physical address.
    # DO NOT rename or delete this method. DO NOT change its arguments.
    def translate(self, address: int, pid: PID) -> int | None:
        return None
