import numpy as np
from datetime import datetime
import os
import pandas as pd
from mesa import Model
from mesa.time import RandomActivation
from mesa.space import MultiGrid
from mesa.datacollection import DataCollector
from agents import ChimpanzeeAgent, BonoboAgent
from animals import Prey
from concurrent.futures import ThreadPoolExecutor
import random
import time

class ALifeModel(Model):
    """A model with a certain number of agents."""
    def __init__(self, num_chimpanzees, num_bonobos, max_age, width=750, height=750, batch_size=10):
        self.max_age = max_age
        self.num_agents = num_chimpanzees + num_bonobos + 60  # 15 of each of the 4 types of prey
        self.width = width
        self.height = height
        self.grid = MultiGrid(self.width, self.height, True)
        self.schedule = RandomActivation(self)
        self.agent_id_counter = 0
        self.batch_size = batch_size  # Define the batch size for processing agents

        # Create arrays for agent data using NumPy
        self.agent_data = np.zeros((self.num_agents, 5))  # Example shape (num_agents, attributes)

        # Create chimpanzees and bonobos
        self.create_agents(num_chimpanzees, ChimpanzeeAgent, (self.width - 1, 0))
        self.create_agents(num_bonobos, BonoboAgent, (0, 0))

        # Define river area
        self.river_start_y = (self.height // 2) - 3
        self.river_end_y = (self.height // 2) + 3

        # Create prey animals
        self.create_prey()

        # Data collector
        # Correct initialization of DataCollector
        self.datacollector = DataCollector(
            agent_reporters={
                "Unique_ID": "unique_id",
                "Energy": "energy",
                "Health": "health",
                "Hunger": "hunger",
                "Age": "age",
                "Status": "status",
                "Gender": "gender",
                "NumOffsprings": "num_offsprings",
                "Parent_Male": "parent_male",
                "Parent_Female": "parent_female",
                "Partner": "partner",
            }
        )
        self.activity_log = []  # Initialize the activity log

    def next_id(self):
        """Generate the next unique ID for an agent."""
        self.agent_id_counter += 1
        return self.agent_id_counter

    def create_agents(self, num_agents, agent_class, position):
        """Create agents at a specified position."""
        for i in range(num_agents):
            agent = agent_class(self, unique_id=self.next_id(), gender="male" if i % 2 == 0 else "female", max_age=self.max_age)
            self.schedule.add(agent)
            self.grid.place_agent(agent, position)

    def create_prey(self):
        """Create prey animals scattered throughout the map."""
        species_list = ["bird", "deer", "warthog"]
        for species in species_list:
            for _ in range(15):
                prey = Prey(self, unique_id=self.next_id(), species=species)
                self.schedule.add(prey)
                while True:
                    x = self.random.randrange(self.width)
                    y = self.random.randrange(self.height)
                    if y < self.river_start_y or y > self.river_end_y:
                        self.grid.place_agent(prey, (x, y))
                        break

        for _ in range(15):
            fish = Prey(self, unique_id=self.next_id(), species="fish")
            self.schedule.add(fish)
            x = self.random.randrange(self.width)
            y = self.random.randrange(self.river_start_y, self.river_end_y + 1)
            self.grid.place_agent(fish, (x, y))

    def step(self, step_number):
        """Advance the model by one step using batch processing."""
        start_time = time.time()
        # step_number = self.schedule.time + 1  # Increment the step number

        # Define batch size
        # batch_size = 10  # Define an appropriate batch size
        agents = list(self.schedule.agents)  # Get the list of agents
        total_agents = len(agents)

        # Process agents in batches
        with ThreadPoolExecutor() as executor:
            futures = []
            for i in range(0, total_agents, self.batch_size):
                # Create a batch of agents
                batch = agents[i:i + self.batch_size]
                # Submit the batch to the executor
                futures.append(executor.submit(self.process_batch, batch, step_number))

            # Wait for all futures to complete
            for future in futures:
                try:
                    future.result()  # Get the result of the future (may raise exceptions)
                except Exception as e:
                    print(f"Error occurred while processing a batch: {e}")

        self.datacollector.collect(self)  # Collect data after all agents have stepped
        end_time = time.time()
        print(f"Step {step_number} executed in {end_time - start_time:.2f} seconds")  # Print timing information

    def process_batch(self, batch, step_number):
        """Process a batch of agents."""
        for agent in batch:
            try:
                # Call the step method for each agent in the batch
                agent.step(step_number)

                # Collect activity for each agent with their current position
                current_position = agent.position  # Get the current position of the agent
                if hasattr(agent, 'activity'):  # Check if the agent has an activity attribute
                    self.activity_log.append({
                        "Step": step_number,
                        "Agent_ID": agent.unique_id,
                        "Activity": agent.activity,
                        "Age": agent.age,
                        "Gender": agent.gender,
                        "Health": agent.health,    # Log health
                        "Energy": agent.energy,     # Log energy
                        "Hunger": agent.hunger,     # Log hunger
                        "Position": current_position  # Log position
                    })

            except Exception as e:
                print(f"Error occurred in agent {agent.unique_id}: {e}")


    def run_model(self, steps):
        """Run the model for a specified number of steps."""
        total_start_time = time.time()
        for step in range(steps):
            self.step(step + 1)
            if not self.check_population():
                print("All agents are dead. Ending simulation.")
                self.save_activity_log()  # Save the activity log before generating data
                self.generate_data()
                break
        else:
            print("Simulation completed without all agents dying.")
            self.save_activity_log
            self.generate_data()

        total_end_time = time.time()
        print(f"Total execution time: {total_end_time - total_start_time:.2f} seconds")

    def check_population(self):
        """Check if there are any living agents."""
        return len([agent for agent in self.schedule.agents if agent.status == "alive"]) > 0

    def generate_data(self):
        """Generate the necessary data before ending the simulation."""
        data = self.datacollector.get_agent_vars_dataframe()
        if not data.empty:
            results_filename = 'C:/AI2/simulation_results.csv'
            self.save_data(data, results_filename)
        else:
            print("No agent data to save.")

    def save_data(self, data, filename):
        """Save agent data to CSV."""
        new_filename = filename
        if os.path.exists(filename):
            timestamp = datetime.now().strftime("%d.%m_%Y-%H.%M")
            new_filename = f"{filename.rsplit('.', 1)[0]} - simulation_{timestamp}.csv"
            os.rename(filename, new_filename)
            print(f"Renamed old results file to: {new_filename}")
        data.to_csv(filename, index=False)  # Save results to a CSV file
        print("Data generated and saved to simulation_results.csv.")

    def save_activity_log(self):
        """Save the activity log to a CSV file."""
        if self.activity_log:
            activity_log_df = pd.DataFrame(self.activity_log)
            activity_log_filename = 'C:/AI2/activity_log.csv'
            
            # Check if the activity log file already exists and prepare to rename it
            if os.path.exists(activity_log_filename):
                timestamp = datetime.now().strftime("%d.%m_%Y-%H.%M")
                new_activity_log_filename = f"{activity_log_filename.rsplit('.', 1)[0]} - simulation_{timestamp}.csv"
                os.rename(activity_log_filename, new_activity_log_filename)
                print(f"Renamed old activity log file to: {new_activity_log_filename}")

            # Save the new activity log
            activity_log_df.to_csv(activity_log_filename, index=False)  # Save the activity log to a CSV file
            print("Activity log saved to activity_log.csv.")
        else:
            print("No activity log to save.")
