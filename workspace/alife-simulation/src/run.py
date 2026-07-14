# src/run.py
from model import ALifeModel

def main():
    # Initialize the model with a specific number of Chimpanzees and Bonobos
    num_chimpanzees = 200  # Adjust the number as needed
    num_bonobos = 200      # Adjust the number as needed
    max_age = 100          # Define the maximum age for agents
    
    # Pass the max_age to the ALifeModel
    model = ALifeModel(num_chimpanzees, num_bonobos, max_age)

    # Run the model for a specified number of steps
    steps = 1500  # Adjust the number of steps as needed
    print(f"Running the model for {steps} steps.")
    model.run_model(steps)

    print("Simulation finished.")

if __name__ == "__main__":
    main()
