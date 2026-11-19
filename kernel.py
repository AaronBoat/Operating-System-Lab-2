### Fill in the following information before submitting
# Group id: 11
# Members: Yizhou Xu, Wendy Wu, Khang Tran


from dataclasses import dataclass
from collections import deque

# PID is just an integer, but it is used to make it clear when a integer is expected to be a valid PID.
PID = int

@dataclass
class Semaphore:
    value: int
    waiting_queue: deque 

@dataclass
class Mutex:
    owner: PID | None
    waiting_queue: deque 


# This class represents the PCB of processes.
# It is only here for your convinience and can be modified however you see fit.y
class PCB:
    pid: PID
    priority: int
    process_type: str
    ticks_used: int

    def __init__(self, pid: PID, priority: int, process_type: str="Foreground"):
        self.pid = pid
        self.priority = priority
        self.process_type = process_type
        self.ticks_used = 0

        # NOTE: process_type default here is Foreground but it doesn't have any meaning -> (FCFS, P, RR have no use for it)
        #       The default argument is provided so the idle PCB constructor call in Kernel __init__ works
        #       (I didn't want to change the init() arguments for Kernel)


# This class represents the Kernel of the simulation.
# The simulator will create an instance of this object and use it to respond to syscalls and interrupts.
# DO NOT modify the name of this class or remove it.
class Kernel:
    scheduling_algorithm: str
    ready_queue: deque[PCB]
    waiting_queue: deque[PCB]
    running: PCB
    idle_pcb: PCB
    semaphores: dict[int, Semaphore]
    mutexes: dict[int, Mutex]

    ## add timer count for RR
    timer_count: int

    # Called before the simulation begins.
    # Use this method to initilize any variables you need throughout the simulation.
    # logger is provided which allows you to include your own print statements in the
    #   output logs. These will not impact grading. This can be done with its .log method
    #   which accepts a string.
    # DO NOT rename or delete this method. DO NOT change its arguments.
    def __init__(self, scheduling_algorithm: str, logger):
        self.scheduling_algorithm = scheduling_algorithm
        self.ready_queue = deque()
        self.waiting_queue = deque()
        self.idle_pcb = PCB(0, 0)
        self.running = self.idle_pcb
    
        self.timer_count = 0                    # Timer interrupts for RR scheduling
        self.foreground_q = deque()             # Foreground queue using RR
        self.background_q = deque()             # Background queue using FCFS
        self.current_level = "Foreground"       # Level currently open
        self.level_count = 0                    # Timer interrupts for ML scheduling

        self.semaphores = {}    #semaphores: index from id to {value,waiting queue}
        self.mutexes = {} #mutexes: index from id to {owner, waiting queue}
    # This method is triggered every time a new process has arrived.
    # new_process is this process's PID.
    # DO NOT rename or delete this method. DO NOT change its arguments.
    def new_process_arrived(self, new_process: PID, priority: int, process_type: str) -> PID:
        pcb = PCB(new_process, priority, process_type)
        if self.scheduling_algorithm == "Multilevel":                           # Use foreground and background queues for ML scheduling
            if process_type == "Foreground": self.foreground_q.append(pcb)
            else: self.background_q.append(pcb)
        else: self.ready_queue.append(pcb)                                      # Use ready_queue for other scheduling
    
        self.choose_next_process()
        return self.running.pid  

    # This method is triggered every time the current process performs an exit syscall.
    # DO NOT rename or delete this method. DO NOT change its arguments.
    ## Todo: 
    def syscall_exit(self) -> PID:
        self.timer_count = 0
        self.running = self.idle_pcb
        self.choose_next_process()
        return self.running.pid
    
    # This method is triggered when the currently running process requests to change its priority.
    # DO NOT rename or delete this method. DO NOT change its arguments.
    def syscall_set_priority(self, new_priority: int) -> PID:
        self.running.priority = new_priority
        self.choose_next_process()
        return self.running.pid


    # This is where you can select the next process to run.
    # This method is not directly called by the simulator and is purely for your convinience.
    # Feel free to modify this method as you see fit.
    # It is not required to actually use this method but it is recommended.
    def choose_next_process(self):
        if not self.ready_queue and not self.foreground_q and not self.background_q:
                return                                                      # Do nothing when all queues are empty
        
        if self.scheduling_algorithm == "FCFS":
            if self.running is self.idle_pcb:
                self.running = self.ready_queue.popleft()


        elif self.scheduling_algorithm == "Priority":
            candidate = self.ready_queue[0]

            for process in self.ready_queue:                                # Find the highest priority process from the ready_queue,
                if process.priority > candidate.priority:                   # then compare it with the current running process
                    candidate = process
                elif process.priority == candidate.priority:                # If same priority, compare by PID (lower PID wins)
                    if process.pid < candidate.pid:
                        candidate = process
            if self.running is self.idle_pcb:                               # If CPU is idle, run the candidate process
                self.ready_queue.remove(candidate)
                self.running = candidate
            elif self.running.priority < candidate.priority:                # If cpu not idle, check if the current running priority
                self.ready_queue.remove(candidate)                          # is smaller than the candidate priority
                self.ready_queue.append(self.running)
                self.running = candidate
            elif self.running.priority == candidate.priority:               # If same priority we need to check pid
                if candidate.pid < self.running.pid:
                    self.ready_queue.remove(candidate)
                    self.ready_queue.append(self.running)
                    self.running = candidate


        elif self.scheduling_algorithm == "RR":
            if self.running is self.idle_pcb:
                self.running = self.ready_queue.popleft()


        elif self.scheduling_algorithm == "Multilevel":
            if self.running is not self.idle_pcb: return                    # Arrivals don't preempt when the CPU is busy
            if self.current_level == "Foreground":
                current_q, other_q, other_level = self.foreground_q, self.background_q, "Background"
            else:
                current_q, other_q, other_level = self.background_q, self.foreground_q, "Foreground"

            if current_q: self.running = current_q.popleft()                # Run the process if the current queue has one
            elif other_q:                                                   # If current queue empty and other queue not empty
                self.current_level = other_level                            # Switch levels, reset timers, and run the available processs
                self.level_count = 0
                self.running = other_q.popleft()
            else: return                                                    # Idle if both queues are empty
            self.timer_count = self.running.ticks_used                      # Restore the RR timer count that was saved
            self.running.ticks_used = 0
    
        
        else:    
            print("Unknown scheduling algorithm")
            
    
    # This method represents the hardware timer interrupt.
    # It is triggered every 10 milliseconds and is the only way our kernel can track passing time.
    # Do not use real time to track how much time has passed as time is simulated.
    # DO NOT rename or delete this method. DO NOT change its arguments.
    def timer_interrupt(self) -> PID:
        if self.scheduling_algorithm == "RR":                               # timer_interrupt() gets called in simulator.py
            if self.running != self.idle_pcb:                               # Modify timer_count when ALGO=RR to simulate RR time quantum
                self.timer_count += 1
                if(self.timer_count == 4):
                    self.timer_count = 0
                    self.ready_queue.append(self.running)
                    self.running = self.idle_pcb
                    self.choose_next_process()
            else:
                self.timer_count = 0
        elif self.scheduling_algorithm == "Multilevel":                     # Separate method for ML scheduling since it handles 2 timers
            self.multilevel_timer()                                         # One timer for RR switching and another for window switching
        return self.running.pid


    # This method is triggered when the currently running process requests to initialize a new semaphore.
    # DO NOT rename or delete this method. DO NOT change its arguments.
    def syscall_init_semaphore(self, semaphore_id: int, initial_value: int):
        self.semaphores[semaphore_id] = Semaphore(initial_value,deque())
        return


    # This method is triggered when the currently running process calls p() on an existing semaphore.
    # DO NOT rename or delete this method. DO NOT change its arguments.
    def syscall_semaphore_p(self, semaphore_id: int) -> PID:
        sem = self.semaphores[semaphore_id]                                 # Get semaphore and update count
        sem.value -= 1
        if sem.value < 0 :                                                        # If a sem is available, consume it and continue running the process
            sem.waiting_queue.append(self.running)                          # If not available, block the process, idle it, and choose another process
            self.running = self.idle_pcb
            if self.scheduling_algorithm=="RR": self.timer_count = 0        # Reset timer_count for RR
            self.choose_next_process()
        return self.running.pid


    # This method is triggered when the currently running process calls v() on an existing semaphore.
    # DO NOT rename or delete this method. DO NOT change its arguments.
    def syscall_semaphore_v(self, semaphore_id: int) -> PID:
        sem = self.semaphores[semaphore_id]                                 # Get semaphore and update count
        sem.value +=1
        
        if sem.value <= 0:                                                  # If a process is waiting, release and run
            woken = self.pick_waiter(sem.waiting_queue)
            sem.waiting_queue.remove(woken)
            self.ready_queue.append(woken)
            self.choose_next_process()
        return self.running.pid


    # This method is triggered when the currently running process requests to initialize a new mutex.
    # DO NOT rename or delete this method. DO NOT change its arguments.
    def syscall_init_mutex(self, mutex_id: int):
        self.mutexes[mutex_id] = Mutex(None,deque())
        return


    # This method is triggered when the currently running process calls lock() on an existing mutex.
    # DO NOT rename or delete this method. DO NOT change its arguments.
    def syscall_mutex_lock(self, mutex_id: int) -> PID:
        mutex = self.mutexes[mutex_id]
        if mutex.owner is None:
            mutex.owner = self.running.pid #if mutext is available, the current process is picked up

        else:
            mutex.waiting_queue.append(self.running) #block current process because mutex is locked add to waiting queue
            self.running = self.idle_pcb

            if self.scheduling_algorithm == "RR":
                self.timer_count = 0

            self.choose_next_process()
        return self.running.pid

    # This method is triggered when the currently running process calls unlock() on an existing mutex.
    # DO NOT rename or delete this method. DO NOT change its arguments.
    def syscall_mutex_unlock(self, mutex_id: int) -> PID:
        mutex = self.mutexes[mutex_id]

        if mutex.waiting_queue: #check if any process are waiting for mutex
            awake = self.pick_waiter(mutex.waiting_queue)  #select process based on scheduling algorithm
            mutex.waiting_queue.remove(awake) #remove selected process from waiting queue
            mutex.owner = awake.pid #transfer the mutext ownership to the selected process
            self.ready_queue.append(awake) #move the process to ready queue
            self.choose_next_process() #schedule next process
        else:
            mutex.owner = None #no waiting processes
            
        return self.running.pid



    """
    -------------------------------------------------------------------
    HELPER FUNCTIONS
    - to test: python3 simulator.py simulations/Semaphore1.json output.txt
    -------------------------------------------------------------------
    """
    # Helper to manage RR and window timers for ML scheduling
    def multilevel_timer(self):
        # If the CPU is idle, start all timers fresh
        if self.running is self.idle_pcb:                                   
            self.timer_count = 0
            self.level_count = 0
            return

        # 1: Record 10ms for both level windows (max 200ms/20ct)
        self.level_count += 1
        if self.current_level == "Foreground": self.timer_count += 1        # Foreground uses RR -> increment timer_count

        # 2: Check if the current level window time is up
        switched = False
        if self.level_count == 20:                                          
            self.level_count = 0
            if self.current_level == "Foreground": other_q = self.background_q
            else: other_q = self.foreground_q

            if other_q:                                                     # Switch if the other level has work
                if self.current_level == "Foreground":                      # Requeue the process before switching
                    if self.timer_count >= 4:                               # Quantum already used up -> normal RR, queue at end
                        self.foreground_q.append(self.running)
                    else:                                                   # Cut off mid-quantum -> resume first, keep RR timer progress
                        self.running.ticks_used = self.timer_count          # Save RR timer progress
                        self.foreground_q.appendleft(self.running)          # Queue at front to resume this process first
                    self.current_level = "Background"
                else:
                    self.background_q.appendleft(self.running)              # FCFS requeues processes being worked on at the start
                    self.current_level = "Foreground"
                self.timer_count = 0
                self.running = self.idle_pcb
                self.choose_next_process()
                switched = True

        # 3. Check if RR timer is up
        if not switched and self.current_level == "Foreground" and self.timer_count == 4:
            self.timer_count = 0
            self.foreground_q.append(self.running)                          # same logic as timer_interrupt() but
            self.running = self.idle_pcb                                    # using foreground_q instead of ready_queue
            self.choose_next_process()

    # Helper to manage semaphore/mutex process picking
    def pick_waiter(self, queue: deque) -> PCB:
        if self.scheduling_algorithm == "Priority":                         # Highest priority wins, ties go to lowest PID
            return min(queue, key=lambda p: (-p.priority, p.pid))           # -priority here to invert min(p) to find max priority then min pid
        else:
            return min(queue, key=lambda p: p.pid)                          # Lowest PID wins for FCFS and RR