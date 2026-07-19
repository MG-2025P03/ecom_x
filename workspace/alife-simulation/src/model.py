# src/model.py
from datetime import datetime
import os
import pandas as pd
from mesa import Model
from mesa.time import RandomActivation
from mesa.space import MultiGrid
from mesa.datacollection import DataCollector
from agents import ChimpanzeeAgent, BonoboAgent  # Import your agent classes

class ALifeModel(Model):
    """A model with a certain number of agents."""
    def __init__(self, num_chimpanzees, num_bonobos, max_age, width=300, height=100):
        self.max_age = max_age  # Store the maximum age
        self.num_agents = num_chimpanzees + num_bonobos
        self.width = width  # Set grid width
        self.height = height  # Set grid height
        self.grid = MultiGrid(self.width, self.height, True)
        self.schedule = RandomActivation(self)
        self.agent_id_counter = 0  # Initialize the ID counter

        # Define the river's position (for example, at row 5)
        self.river_row = height // 2  # Place the river in the middle of the grid

        # Create agents
        self.create_agents(num_chimpanzees, ChimpanzeeAgent, "male", "female")
        self.create_agents(num_bonobos, BonoboAgent, "female", "male")

        # Data collector to gather statistics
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
                # Removed "Activity" from data collection
            }
        )

        # Activity log collector
        self.activity_log = []  # Initialize a list to collect activity logs

    def create_agents(self, num_agents, agent_class, gender1, gender2):
        """Create agents of a specific class and add them to the model."""
        for i in range(num_agents):
            gender = gender1 if i % 2 == 0 else gender2  # Alternate genders
            agent = agent_class(self, unique_id=self.next_id(), gender=gender, max_age=self.max_age)
            self.schedule.add(agent)
            # Add agents to the grid
            x = self.random.randrange(self.grid.width)
            y = self.random.randrange(self.grid.height)
            self.grid.place_agent(agent, (x, y))

    def next_id(self):
        """Generate the next unique ID for an agent."""
        self.agent_id_counter += 1
        return self.agent_id_counter

    def step(self):
        """Advance the model by one step."""
        step_number = self.schedule.time + 1  # Get the current step number (incremented for display)

        for agent in self.schedule.agents:
            agent.step(step_number)  # Pass the current step number to each agent

            # Check if agent's position is valid
            if agent.pos is not None:
                pos = self.grid.get_cell_list_contents([agent.pos])
                current_position = pos[0].position if pos else (None, None)
            else:
                current_position = (None, None)  # Default value if position is None

            # Collect activity for each agent with their current position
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

        # Collect data after each step
        self.datacollector.collect(self)  # Collect data after each step

    def check_population(self):
        """Check if there are any living agents."""
        alive_agents = [agent for agent in self.schedule.agents if agent.status == "alive"]
        return len(alive_agents) > 0

    def generate_data(self):
        """Generate the necessary data before ending the simulation."""
        # Collect and save data
        data = self.datacollector.get_agent_vars_dataframe()
        # Save agent data
        if not data.empty:
            results_filename = 'C:/AI2/simulation_results.csv'
            self.save_data(data, results_filename)  # Save results to a CSV file
        else:
            print("No agent data to save.")

        # Save activity log
        self.save_activity_log()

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

    def run_model(self, steps):
        """Run the model for a specified number of steps."""
        for step in range(steps):
            self.step()

            # Check if the population is zero or negative
            if not self.check_population():
                print("All agents are dead. Ending simulation.")
                self.generate_data()  # Ensure data is generated before ending
                break  # Exit the loop if no agents are alive
        else:
            # If the loop completes normally, generate data
            print("Simulation completed without all agents dying.")
            self.generate_data()
