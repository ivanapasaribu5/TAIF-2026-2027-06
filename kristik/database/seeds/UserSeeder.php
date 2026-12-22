<?php

use App\User;
use App\Models\Address;
use Illuminate\Database\Seeder;

class UserSeeder extends Seeder
{
    /**
     * Run the database seeds.
     *
     * @return void
     */
    public function run()
    {
        $users = [];
        $jobs = ['Penenun', 'Desainer', 'Lainnya'];
        $last = User::orderBy('id', 'desc')->first()->id;

        for ($i=$last+1; $i < $last+21; $i++) { 
            array_push($users, [
                'name' => "User {$i}",
                'email' => "user{$i}@app.com",
                'password' => bcrypt('password'),
                'job' => $jobs[array_rand($jobs)]
            ]);
        }

        foreach ($users as $user) {
            $newUser = User::create($user);
            Address::create([
                'province' => 'Jawa Tengah',
                'city' => 'Kota Semarang',
                'user_id' => $newUser->id
            ]);
        }
    }
}
