### Fill in the following information before submitting
# Group id: 11
# Members: Yizhou Xu, Wendy Wu, Khang Tran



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

        self.free_holes = []

        if memory_size > 0xA00000:
            self.free_holes.append(
                (0xA00000, memory_size - 0xA00000)
            )

        self.mmu.segments = {}
    
    # Allocate memory using the best-fit algorithm
    # Select the smallest available hole that can fit the requested size
    # If there is multiple holes with same size, select one with lowest address
    # return the physical base address or none if the allocation fails
    def allocate_memory(self, size):
        if size == 0:
            return None

        best_index = None

        for i, (base, hole_size) in enumerate(self.free_holes):
            if hole_size >= size:
                if best_index is None:
                    best_index = i
                else:
                    best_base, best_size = self.free_holes[best_index]

                    if hole_size < best_size:
                        best_index = i
                    elif hole_size == best_size and base < best_base:
                        best_index = i

        if best_index is None:
            return None

        base, hole_size = self.free_holes.pop(best_index)

        if hole_size > size:
            self.free_holes.append(
                (base + size, hole_size - size)
            )

        return base

    # Releases an allocated memory block by adding it back to the free holes list
    # Calls coalesce_memory() to merge adjacent free holes
    def free_memory(self, base, size):
        if size == 0:
            return

        self.free_holes.append((base, size))
        self.coalesce_memory()

    # Sorts free memory holes by their starting addresses
    # Merges adjacent free holes into a single larger hole to reduce external fragmentation
    def coalesce_memory(self):
        self.free_holes.sort()

        merged = []

        for base, size in self.free_holes:
            if merged:
                prev_base, prev_size = merged[-1]

                if prev_base + prev_size == base:
                    merged[-1] = (prev_base, prev_size + size)
                else:
                    merged.append((base, size))
            else:
                merged.append((base, size))

        self.free_holes = merged

    # This function is triggered every time a new process has arrived.
    # new_process is this process's PID.
    # priority is the priority of new_process.
    # DO NOT rename or delete this method. DO NOT change its arguments.
    def new_process_arrived(self, new_process: PID, priority: int, process_type: str, stack_memory_needed: int, heap_memory_needed: int) -> PID:
        stack_base = self.allocate_memory(stack_memory_needed)

        if stack_base is None and stack_memory_needed > 0:
            return -1

        heap_base = None

        if heap_memory_needed > 0:
            heap_base = self.allocate_memory(heap_memory_needed)

            if heap_base is None:
                self.free_memory(stack_base, stack_memory_needed)
                return -1

        self.mmu.segments[new_process] = {
            "stack": (stack_base, stack_memory_needed),
            "heap": (heap_base, heap_memory_needed)
        }

        self.ready_queue.append(PCB(new_process, priority, process_type))
        if self.scheduling_algorithm == MULTILEVEL and self.running is self.idle_pcb:
            self.active_queue_num_ticks = 0
        self.choose_next_process()
        return self.running.pid  

    # This function is triggered every time the current process performs an exit syscall.
    # DO NOT rename or delete this method. DO NOT change its arguments.
    def syscall_exit(self) -> PID:
        pid = self.running.pid
        segments = self.mmu.segments.pop(pid, None)

        if segments is not None:
            stack_base, stack_size = segments["stack"]
            heap_base, heap_size = segments["heap"]

            self.free_memory(stack_base, stack_size)
            self.free_memory(heap_base, heap_size)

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
        self.logger = logger
        self.segments = {}

    # Translate the virtual address to its physical address.
    # If it is not a valid address for the given process, return None which will cause a segmentation fault.
    # If it is valid, translate the given virtual address to its physical address.
    # DO NOT rename or delete this method. DO NOT change its arguments.
    def translate(self, address: int, pid: PID) -> int | None:
        if pid not in self.segments:
            return None
        stack_base, stack_size = self.segments[pid]["stack"]
        heap_base, heap_size = self.segments[pid]["heap"]
        stack_top = 0xEFFFFFFF
        stack_bottom = stack_top - stack_size + 1
        heap_start = 0x20000000

        if stack_size > 0 and stack_bottom <= address <= stack_top:
            return stack_base + (address - stack_bottom)

        if heap_size > 0 and heap_start <= address < heap_start + heap_size:
            return heap_base + (address - heap_start)

        return None
    