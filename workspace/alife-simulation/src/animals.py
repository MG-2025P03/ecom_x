from mesa import Agent
import random

class Prey(Agent):
    """Class representing prey animals."""
    def __init__(self, model, unique_id, species, gender="unknown"):
        super().__init__(unique_id, model)
        self.species = species
        self.position = (random.randrange(model.width), random.randrange(model.height))
        self.status = "alive"
        self.age = 0
        self.health = 100
        self.energy = 100
        self.hunger = 0
        self.genotype = None
        self.max_age = 20  # Maximum age before they die
        self.activity = ""  # Initialize activity attribute
        self.activity_log = []  # Log of activities and movements
        self.gender = gender
        self.parent_male = None  # Store the unique_id of the male parent
        self.parent_female = None  # Store the unique_id of the female parent
        self.color = self.set_color()

        # Set reproduction age based on species
        self.reproduction_age_range = self.set_reproduction_age()

    def set_reproduction_age(self):
        """Set reproduction age limits based on species."""
        if self.species in ["chimpanzee", "bonobo"]:
            return (20, 30)  # Reproduction age for primates
        elif self.species == "fish":
            return (5, 10)  # Reproduction age for fish
        elif self.species == "warthog":
            return (6, 10)  # Reproduction age for warthogs
        elif self.species == "deer":
            return (5, 8)   # Reproduction age for deer
        elif self.species == "bird":
            return (5, 8)   # Reproduction age for birds
        return (0, 0)  # Default values

    def reproduce(self):
        """Allow the agent to reproduce if it meets the age requirement."""
        if self.reproduction_age_range[0] <= self.age <= self.reproduction_age_range[1]:
            # Logic for reproduction
            # For example, create a new agent of the same species
            new_agent = Prey(self.model, unique_id=self.model.next_id(), species=self.species)
            self.model.schedule.add(new_agent)
            # Place the new agent in a random position
            self.model.grid.place_agent(new_agent, (random.randrange(self.model.width), random.randrange(self.model.height)))
            print(f"{self.species} (ID: {self.unique_id}) has reproduced.")

    def step(self, step_number):
        """Perform actions: eat, reproduce, or move."""
        if self.hunger > 5:
            self.eat()
        if self.age >= self.reproduction_age_range[0]:  # Check if of reproductive age
            self.reproduce()
        #else:
            # Placeholder for sleep logic
        #    pass
        #self.move()  # Move after actions

    def set_color(self):
        """Set color based on species."""
        if self.species == "bird":
            return "yellow"
        elif self.species == "deer":
            return "brown"
        elif self.species == "warthog":
            return "gray"
        elif self.species == "fish":
            return "blue"
        return "white"
    
    def move(self):
        """Move the prey randomly."""
        if self.species == "fish":
            self.move_in_river()
        else:
            dx = random.choice([-1, 0, 1])
            dy = random.choice([-1, 0, 1])
            new_x = max(0, min(self.model.width - 1, self.position[0] + dx))
            new_y = max(0, min(self.model.height - 1, self.position[1] + dy))
            self.position = (new_x, new_y)

    def move_in_river(self):
        """Move the fish randomly within the river."""
        dx = random.choice([-1, 0, 1])
        new_x = max(0, min(self.model.width - 1, self.position[0] + dx))
        river_start_y = (self.model.height // 2) - 3
        river_end_y = (self.model.height // 2) + 3
        new_y = random.randint(river_start_y, river_end_y)
        self.position = (new_x, new_y)

    def log_activity(self, step_number):
        """Log the current activity along with genome information."""
        activity_entry = {
            "Step": step_number,
            "Agent_ID": self.unique_id,
            "Activity": self.activity,
            "Age": self.age,
            "Gender": self.gender,
            "Health": self.health,
            "Energy": self.energy,
            "Hunger": self.hunger,
            "Position": self.position,
            "Status": self.status,
            "Genome": self.genotype  # Save the genome information
        }
        self.activity_log.append(activity_entry)